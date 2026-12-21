package ac.mvr.phone.logic

import kotlinx.serialization.Serializable

// A voice the desktop speaks in; the phone's own voice has the empty id.
@Serializable
data class DeskVoice(val id: String, val label: String)

const val PHONE_VOICE = ""
const val SPEECH_FIRST_CHARS = 120
const val SPEECH_CHUNK_CHARS = 320

private val SENTENCE_END = Regex("(?<=[.!?…])\\s+|\\s*\\n+\\s*")

// A sentence longer than a chunk is cut at its last comma, else its last space.
private fun cut(sentence: String, max: Int): List<String> {
    val parts = mutableListOf<String>()
    var rest = sentence
    while (rest.length > max) {
        val comma = rest.lastIndexOf(", ", max).takeIf { it > max / 2 }?.plus(1)
        val at = comma ?: rest.lastIndexOf(' ', max).takeIf { it > 0 } ?: max
        parts += rest.substring(0, at).trim()
        rest = rest.substring(at).trim()
    }
    parts += rest
    return parts
}

// A reply split for the desktop voice: a short first piece so the voice starts
// within a couple of seconds, then whole sentences joined up to a size the
// desktop speaks faster than the phone plays the piece before it.
fun speechChunks(text: String): List<String> {
    val sentences = text.trim().split(SENTENCE_END).flatMap { cut(it.trim(), SPEECH_CHUNK_CHARS) }.filter { it.isNotBlank() }
    val chunks = mutableListOf<String>()
    var open = ""
    for (sentence in sentences) {
        val limit = if (chunks.isEmpty()) SPEECH_FIRST_CHARS else SPEECH_CHUNK_CHARS
        open = when {
            open.isEmpty() -> sentence
            open.length + 1 + sentence.length <= limit -> "$open $sentence"
            else -> {
                chunks += open
                sentence
            }
        }
    }
    if (open.isNotEmpty()) chunks += open
    return chunks
}

private val DETAIL = Regex("\"detail\":\\s*\"([^\"]+)\"")
private val BUSY = Regex("gpu busy: GPU held by (.+?) \\(pid=\\d+\\)(?:, ~(\\d+)s remaining)?")

// Why the desktop voice did not speak, in the desktop's own words when it gave
// some; a busy GPU is told as who holds it and for about how many minutes.
fun speechFailure(message: String?): String {
    val said = message?.let { DETAIL.find(it)?.groupValues?.get(1) ?: it } ?: "no answer from the desktop"
    val busy = BUSY.find(said) ?: return said
    val (holder, seconds) = busy.destructured
    val left = seconds.toIntOrNull()?.let { ", about ${(it + 59) / 60} min more" }.orEmpty()
    return "the desktop's GPU is busy with $holder$left"
}

class Pcm(val rate: Int, val channels: Int, val start: Int, val end: Int) {
    val frames: Int get() = (end - start) / (2 * channels)
}

private fun le16(bytes: ByteArray, at: Int): Int = (bytes[at].toInt() and 0xff) or ((bytes[at + 1].toInt() and 0xff) shl 8)

private fun le32(bytes: ByteArray, at: Int): Long = le16(bytes, at).toLong() or (le16(bytes, at + 2).toLong() shl 16)

private fun tag(bytes: ByteArray, at: Int): String = String(bytes, at, 4, Charsets.US_ASCII)

// Where the samples of a 16-bit PCM WAV sit; null for anything else.
fun pcmOf(wav: ByteArray): Pcm? {
    if (wav.size < 12 || tag(wav, 0) != "RIFF" || tag(wav, 8) != "WAVE") return null
    var at = 12
    var format = 0
    var channels = 0
    var rate = 0
    var bits = 0
    var data: Pair<Int, Int>? = null
    while (data == null && at + 8 <= wav.size) {
        val size = le32(wav, at + 4)
        val body = at + 8
        val id = tag(wav, at)
        if (id == "fmt " && size >= 16 && body + 16 <= wav.size) {
            format = le16(wav, body)
            channels = le16(wav, body + 2)
            rate = le32(wav, body + 4).toInt()
            bits = le16(wav, body + 14)
        }
        if (id == "data") data = body to minOf(wav.size.toLong(), body + size).toInt()
        at = (body + size + (size and 1L)).coerceAtMost(Int.MAX_VALUE.toLong()).toInt()
    }
    val playable = format == 1 && bits == 16 && rate > 0 && channels in 1..2
    return data?.takeIf { playable }?.let { (start, end) -> Pcm(rate, channels, start, end) }
}
