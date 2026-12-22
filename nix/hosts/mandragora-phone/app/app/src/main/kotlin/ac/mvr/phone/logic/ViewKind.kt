package ac.mvr.phone.logic

enum class ViewKind { IMAGE, VIDEO, AUDIO, PDF, OFFICE, TEXT, WEB, OTHER }

private val OFFICE_TYPES = mapOf(
    "application/msword" to "doc",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document" to "docx",
    "application/vnd.oasis.opendocument.text" to "odt",
    "application/rtf" to "rtf",
    "text/rtf" to "rtf",
    "application/vnd.ms-excel" to "xls",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" to "xlsx",
    "application/vnd.oasis.opendocument.spreadsheet" to "ods",
    "application/vnd.ms-powerpoint" to "ppt",
    "application/vnd.openxmlformats-officedocument.presentationml.presentation" to "pptx",
    "application/vnd.oasis.opendocument.presentation" to "odp",
)

private val VAGUE_TYPES = setOf("application/octet-stream", "application/x-download", "binary/octet-stream", "*/*")

// Android reads .ts as an MPEG stream; the ones that reach this app are TypeScript.
private val CODE_ENDINGS = setOf("ts", "mts")

fun fileEnding(name: String): String = name.substringAfterLast('.', "").lowercase()

// The sender's type, unless it says nothing; then what the name's ending means.
fun knownType(said: String?, byEnding: String?): String? = said?.substringBefore(';')?.trim()?.lowercase()?.takeIf { it.isNotEmpty() && it !in VAGUE_TYPES } ?: byEnding

fun officeKind(name: String, mime: String?): String? = fileEnding(name).takeIf { it in OFFICE_TYPES.values } ?: OFFICE_TYPES[mime]

fun viewKind(name: String, mime: String?): ViewKind = when {
    officeKind(name, mime) != null -> ViewKind.OFFICE
    fileEnding(name) in CODE_ENDINGS -> ViewKind.TEXT
    mime == null -> ViewKind.TEXT
    mime == "image/svg+xml" -> ViewKind.OTHER
    mime.startsWith("image/") -> ViewKind.IMAGE
    mime.startsWith("video/") -> ViewKind.VIDEO
    mime.startsWith("audio/") || mime == "application/ogg" -> ViewKind.AUDIO
    mime == "application/pdf" -> ViewKind.PDF
    mime == "text/html" || mime == "application/xhtml+xml" -> ViewKind.WEB
    mayBeText(mime) -> ViewKind.TEXT
    else -> ViewKind.OTHER
}

// A file name a stranger chose, made safe to create in a folder of the app's own.
fun safeName(name: String): String = fileName(name).replace(Regex("[\\p{Cntrl}/\\\\]"), "_").takeLast(120).takeIf { it.any { c -> c != '.' && c != ' ' } } ?: "file"

const val ZOOM_MAX = 6f

// How far a zoomed page may slide: up to its own edge, never past it.
fun panLimit(size: Float, scale: Float): Float = (size * (scale - 1f) / 2f).coerceAtLeast(0f)
