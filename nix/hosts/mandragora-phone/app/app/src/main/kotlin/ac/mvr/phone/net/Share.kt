package ac.mvr.phone.net

import kotlinx.serialization.Serializable
import okhttp3.MediaType
import okhttp3.MediaType.Companion.toMediaTypeOrNull
import okhttp3.MultipartBody
import okhttp3.RequestBody
import okio.BufferedSink
import java.io.IOException
import java.io.InputStream
import java.io.OutputStream

@Serializable
data class ShareItem(
    val id: String,
    val ts: String? = null,
    val name: String = "",
    val size: Long = 0,
    val mime: String = "application/octet-stream",
    val sender: String = "",
    val message: String = "",
) {
    val shown: String get() = name.ifBlank { "file" }
}

@Serializable
data class ShareList(val items: List<ShareItem> = emptyList())

@Serializable
data class ShareMade(val ok: Boolean = false, val token: String = "", val url: String = "")

class StreamBody(
    private val type: String,
    private val length: Long,
    private val open: () -> InputStream?,
    private val onProgress: (Long) -> Unit,
) : RequestBody() {
    override fun contentType(): MediaType? = type.toMediaTypeOrNull()

    override fun contentLength(): Long = length

    override fun writeTo(sink: BufferedSink) {
        val input = open() ?: throw IOException("could not read the file")
        input.use { stream ->
            val buffer = ByteArray(64 * 1024)
            var done = 0L
            while (true) {
                val n = stream.read(buffer)
                if (n < 0) break
                sink.write(buffer, 0, n)
                done += n
                onProgress(done)
            }
        }
    }
}

class ShareClient(private val base: () -> String) {
    private suspend fun list(path: String): List<ShareItem> = json.decodeFromString<ShareList>(Http.get("${base()}/$path")).items

    suspend fun received(): List<ShareItem> = list("inbox/api")

    suspend fun files(): List<ShareItem> = list("drops/api")

    suspend fun texts(): List<ShareItem> = list("pastes/api")

    suspend fun drop(name: String, file: StreamBody, message: String): ShareMade {
        val form = MultipartBody.Builder()
            .setType(MultipartBody.FORM)
            .addFormDataPart("file", name, file)
            .addFormDataPart("message", message)
            .build()
        return json.decodeFromString(Http.upload("${base()}/api/drop", form))
    }

    suspend fun paste(text: String): ShareMade {
        val form = MultipartBody.Builder().setType(MultipartBody.FORM).addFormDataPart("content", text).build()
        return json.decodeFromString(Http.upload("${base()}/api/paste", form))
    }

    suspend fun forgetReceived(id: String) {
        Http.delete("${base()}/api/inbox/$id")
    }

    suspend fun forgetLink(path: String, id: String) {
        Http.delete("${base()}/api/${if (path == "p") "paste" else "drop"}/$id")
    }

    suspend fun save(id: String, out: OutputStream, onProgress: (Long, Long) -> Unit) =
        Http.download("${base()}/inbox/$id/download", out, onProgress)
}
