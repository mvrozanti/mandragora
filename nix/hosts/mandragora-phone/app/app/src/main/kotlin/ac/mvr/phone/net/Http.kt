package ac.mvr.phone.net

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonObject
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody
import okhttp3.RequestBody.Companion.toRequestBody
import java.io.IOException
import java.io.OutputStream
import java.util.concurrent.TimeUnit

val json = Json { ignoreUnknownKeys = true; isLenient = true; explicitNulls = false }

class Unreachable(message: String, cause: Throwable? = null) : IOException(message, cause)

object Http {
    val client: OkHttpClient = OkHttpClient.Builder()
        .connectTimeout(2500, TimeUnit.MILLISECONDS)
        .readTimeout(12, TimeUnit.SECONDS)
        .writeTimeout(5, TimeUnit.SECONDS)
        .retryOnConnectionFailure(true)
        .build()

    private val jsonType = "application/json; charset=utf-8".toMediaType()

    private val patient: OkHttpClient by lazy { client.newBuilder().readTimeout(180, TimeUnit.SECONDS).build() }

    private val sending: OkHttpClient by lazy { client.newBuilder().writeTimeout(60, TimeUnit.SECONDS).readTimeout(180, TimeUnit.SECONDS).build() }

    suspend fun upload(url: String, body: RequestBody): String = withContext(Dispatchers.IO) {
        execute(Request.Builder().url(url).post(body).build(), sending)
    }

    suspend fun get(url: String, headers: Map<String, String> = emptyMap(), long: Boolean = false, using: OkHttpClient? = null): String = withContext(Dispatchers.IO) {
        val builder = Request.Builder().url(url)
        headers.forEach { (k, v) -> builder.header(k, v) }
        execute(builder.build(), using ?: if (long) patient else client)
    }

    suspend fun post(
        url: String,
        body: JsonElement?,
        headers: Map<String, String> = emptyMap(),
        long: Boolean = false,
        using: OkHttpClient? = null,
    ): String = withContext(Dispatchers.IO) {
        val payload = (body?.toString() ?: "").toRequestBody(jsonType)
        val builder = Request.Builder().url(url).post(payload)
        headers.forEach { (k, v) -> builder.header(k, v) }
        execute(builder.build(), using ?: if (long) patient else client)
    }

    suspend fun patch(url: String, body: JsonElement?, headers: Map<String, String> = emptyMap()): String = withContext(Dispatchers.IO) {
        val payload = (body?.toString() ?: "").toRequestBody(jsonType)
        val builder = Request.Builder().url(url).patch(payload)
        headers.forEach { (k, v) -> builder.header(k, v) }
        execute(builder.build())
    }

    suspend fun postBytes(url: String, bytes: ByteArray, type: String, headers: Map<String, String> = emptyMap()): String = withContext(Dispatchers.IO) {
        val builder = Request.Builder().url(url).post(bytes.toRequestBody(type.toMediaType()))
        headers.forEach { (k, v) -> builder.header(k, v) }
        execute(builder.build())
    }

    suspend fun delete(url: String, headers: Map<String, String> = emptyMap()): String = withContext(Dispatchers.IO) {
        val builder = Request.Builder().url(url).delete()
        headers.forEach { (k, v) -> builder.header(k, v) }
        execute(builder.build())
    }

    // A body makes it a POST that may take minutes (the desktop voice loads its model on the first one).
    suspend fun bytes(url: String, body: JsonElement? = null): ByteArray? = withContext(Dispatchers.IO) {
        val builder = Request.Builder().url(url)
        if (body != null) builder.post(body.toString().toRequestBody(jsonType))
        val request = builder.build()
        try {
            (if (body != null) patient else client).answered(request) { response ->
                if (response.code == 404) return@answered null
                if (!response.isSuccessful) throw IOException("${response.code} ${request.url.encodedPath}: ${response.body?.string().orEmpty().take(160)}")
                response.body?.bytes()
            }
        } catch (err: IOException) {
            throw told(err, request)
        }
    }

    suspend fun download(
        url: String,
        out: OutputStream,
        onProgress: (Long, Long) -> Unit,
        headers: Map<String, String> = emptyMap(),
        body: RequestBody? = null,
    ) = withContext(Dispatchers.IO) {
        val builder = Request.Builder().url(url)
        if (body != null) builder.post(body)
        headers.forEach { (k, v) -> builder.header(k, v) }
        val request = builder.build()
        try {
            (if (body != null) sending else client).answered(request) { response ->
                if (!response.isSuccessful) throw IOException("${response.code} ${request.url.encodedPath}: ${response.body?.string().orEmpty().take(160)}")
                val answer = response.body ?: throw IOException("empty body")
                val total = answer.contentLength()
                var done = 0L
                answer.byteStream().use { input ->
                    val buffer = ByteArray(64 * 1024)
                    while (true) {
                        val n = input.read(buffer)
                        if (n < 0) break
                        out.write(buffer, 0, n)
                        done += n
                        onProgress(done, total)
                    }
                }
            }
        } catch (err: IOException) {
            throw told(err, request)
        }
    }

    private suspend fun execute(request: Request, using: OkHttpClient = client): String {
        try {
            return using.answered(request) { response ->
                val text = response.body?.string() ?: ""
                if (!response.isSuccessful) throw IOException("${response.code} ${request.url.encodedPath}: ${text.take(160)}")
                text
            }
        } catch (err: IOException) {
            throw told(err, request)
        }
    }

    fun obj(text: String): JsonObject = json.parseToJsonElement(text).jsonObject
}
