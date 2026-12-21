package ac.mvr.phone.logic

import ac.mvr.phone.net.CodePart
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull

// Claude Code's tool for handing the user a file it made; the input names the files by their path on the desktop.
private val SEND_TOOLS = setOf("SendUserFile")

fun isSentFiles(part: CodePart): Boolean = part.type == "tool" && part.tool in SEND_TOOLS

fun sentFiles(part: CodePart): List<String> =
    (part.state?.input?.get("files") as? JsonArray).orEmpty()
        .mapNotNull { (it as? JsonPrimitive)?.takeIf { p -> p.isString }?.contentOrNull?.trim() }
        .filter { it.isNotEmpty() }

fun sentCaption(part: CodePart): String? =
    (part.state?.input?.get("caption") as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull?.trim()?.ifEmpty { null }

fun fileName(path: String): String = path.trimEnd('/').substringAfterLast('/').ifEmpty { path }

fun fileFolder(path: String): String = path.trimEnd('/').substringBeforeLast('/', "").replace(Regex("^/home/[^/]+"), "~")

// Types a phone app shows better than plain text; anything else that reads as
// text opens in the app's own viewer, since phones rarely carry an app for
// code, logs or config files.
fun mayBeText(mime: String?): Boolean = when {
    mime == null -> true
    mime == "text/html" -> false
    mime.startsWith("text/") -> true
    mime.startsWith("application/") -> mime != "application/pdf"
    else -> false
}

const val TEXT_VIEW_BYTES = 2 * 1024 * 1024

// The file's text when it is UTF-8 without NUL bytes, cut at TEXT_VIEW_BYTES; null when it is binary.
fun textOf(bytes: ByteArray): String? {
    val head = bytes.copyOf(minOf(bytes.size, TEXT_VIEW_BYTES))
    val decoder = Charsets.UTF_8.newDecoder()
        .onMalformedInput(java.nio.charset.CodingErrorAction.REPORT)
        .onUnmappableCharacter(java.nio.charset.CodingErrorAction.REPORT)
    val buffer = java.nio.ByteBuffer.wrap(head)
    val chars = java.nio.CharBuffer.allocate(head.size + 1)
    val result = decoder.decode(buffer, chars, true)
    // A cut can split one multi-byte character at the very end; that alone is not binary.
    val split = result.isError && head.size < bytes.size && buffer.remaining() <= 3
    val binary = head.any { it == 0.toByte() } || (result.isError && !split)
    chars.flip()
    return if (binary) null else chars.toString()
}
