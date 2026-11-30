package ac.mvr.phone.logic

import java.time.Instant
import java.util.Locale

const val SHARE_BASE = "https://share.mvr.ac"

enum class LinkKind(val path: String, val word: String) { FILE("d", "file"), TEXT("p", "text") }

data class SharedLink(val kind: LinkKind, val id: String, val name: String, val size: Long, val ts: String?) {
    val url: String get() = "$SHARE_BASE/${kind.path}/$id"
    val key: String get() = "${kind.path}:$id"
}

fun newestFirst(links: List<SharedLink>): List<SharedLink> = links.sortedByDescending { it.ts.orEmpty() }

fun sizeLabel(bytes: Long): String {
    if (bytes < 1024) return "$bytes B"
    val units = listOf("KB", "MB", "GB")
    var size = bytes / 1024.0
    var unit = 0
    while (size >= 1024 && unit < units.lastIndex) {
        size /= 1024
        unit++
    }
    return String.format(Locale.ROOT, "%.1f %s", size, units[unit])
}

fun agoLabel(iso: String?, nowMs: Long): String {
    val ms = iso?.let { runCatching { Instant.parse(it).toEpochMilli() }.getOrNull() } ?: return ""
    val seconds = (nowMs - ms) / 1000
    return when {
        seconds < 60 -> "now"
        seconds < 3600 -> "${seconds / 60} m ago"
        seconds < 86400 -> "${seconds / 3600} h ago"
        else -> "${seconds / 86400} d ago"
    }
}

fun receivedCaption(sender: String, size: Long, ts: String?, nowMs: Long): String =
    listOf(sender.trim(), sizeLabel(size), agoLabel(ts, nowMs)).filter { it.isNotEmpty() }.joinToString(" · ")

fun linkCaption(link: SharedLink, nowMs: Long): String =
    listOf(link.kind.word, sizeLabel(link.size), agoLabel(link.ts, nowMs)).filter { it.isNotEmpty() }.joinToString(" · ")

fun sentSaid(names: List<String>, failed: Int): String {
    val made = when (names.size) {
        0 -> null
        1 -> "link copied · ${names[0]}"
        else -> "${names.size} links copied"
    }
    val lost = if (failed > 0) "$failed not sent" else null
    return listOfNotNull(made, lost).joinToString(" · ").ifEmpty { "nothing sent" }
}

fun percent(done: Long, total: Long): Int = if (total <= 0) 0 else ((done * 100) / total).toInt().coerceIn(0, 100)
