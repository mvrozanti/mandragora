package ac.mvr.phone.net

import ac.mvr.phone.logic.DeskVoice
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.RequestBody.Companion.asRequestBody
import java.io.File
import java.io.IOException

@Serializable
data class SttResult(
    val text: String = "",
    val language: String = "",
    @SerialName("language_probability") val probability: Double = 0.0,
    val duration: Double = 0.0,
    val task: String = "transcribe",
    @SerialName("elapsed_seconds") val elapsed: Double = 0.0,
)

@Serializable
data class SttHolder(val name: String? = null, @SerialName("held_seconds") val held: Double = 0.0)

@Serializable
data class SttStatus(
    @SerialName("model_loaded") val loaded: Boolean = false,
    @SerialName("gpu_lock_holder") val holder: SttHolder? = null,
)

@Serializable
data class DeskVoices(val voices: List<DeskVoice> = emptyList())

class SttClient(private val baseUrl: () -> String) {
    suspend fun status(): SttStatus = json.decodeFromString(Http.get("${baseUrl()}/api/stt/status"))

    // Whisper, and the desktop voice too when one is picked, so the first reply is not held up loading it.
    suspend fun warmup(voice: String = "") {
        Http.post("${baseUrl()}/api/stt/warmup", if (voice.isEmpty()) null else buildJsonObject { put("voice", voice) }, long = true)
    }

    suspend fun voices(): List<DeskVoice> = json.decodeFromString<DeskVoices>(Http.get("${baseUrl()}/api/stt/voices")).voices

    suspend fun speak(text: String, voice: String, language: String): ByteArray =
        Http.bytes("${baseUrl()}/api/stt/speak", buildJsonObject {
            put("text", text)
            put("voice", voice)
            put("language", language)
        }) ?: throw IOException("the desktop has no voice to speak with")

    suspend fun transcribe(file: File, type: String, task: String, language: String?): SttResult {
        val spoken = language?.takeIf { it.isNotBlank() }?.let { "&language=$it" } ?: ""
        return json.decodeFromString(Http.upload("${baseUrl()}/api/transcribe?task=$task$spoken", file.asRequestBody(type.toMediaType())))
    }
}
