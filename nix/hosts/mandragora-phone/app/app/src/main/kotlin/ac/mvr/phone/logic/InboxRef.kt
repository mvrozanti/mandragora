package ac.mvr.phone.logic

import ac.mvr.phone.net.InboxItem
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.longOrNull

private fun InboxItem.refLong(name: String): Long? = (ref?.get(name) as? JsonPrimitive)?.longOrNull

private fun InboxItem.refText(name: String): String? = (ref?.get(name) as? JsonPrimitive)?.contentOrNull

/** The trigger a watch push is a copy of; the trigger itself lives on the watch screen. */
fun InboxItem.watchEvent(): Long? = if (source == "watch") refLong("event") else null

fun InboxItem.watcherId(): Long? = if (source == "watch") refLong("watcher") else null

fun InboxItem.isWatchCopy(): Boolean = watchEvent() != null

/** Messages about one thing share a key; open says it still needs you. With [repeats], the sender re-sends it that often while it lasts. */
data class Thread(val key: String, val open: Boolean, val repeats: Long? = null)

private const val PAGE_REPEATS = 3600L
private val HEALTH = Regex("""^(FAILED|RECOVERED|CRASH LOOP|STILL LOOPING|DOWN) on ([^:\s]+):\s*([^\s,(]*)""")

fun InboxItem.thread(): Thread? {
    val key = refText("key")
    return if (key != null) Thread(key, refText("state") != "closed", refLong("repeats")) else legacyHealth()
}

// Health pages sent before they carried a key: the same key, read off the headline unit-health-notify writes.
private fun InboxItem.legacyHealth(): Thread? {
    val match = HEALTH.find(text.lineSequence().first()).takeIf { source == "health" } ?: return null
    val (what, host, unit) = match.destructured
    return when (what) {
        "FAILED" -> Thread("health/$host/$unit", open = true)
        "RECOVERED" -> Thread("health/$host/$unit", open = false)
        "DOWN" -> Thread("health/$host/down", open = true, repeats = PAGE_REPEATS)
        else -> Thread("health/$host/$unit", open = true, repeats = PAGE_REPEATS)
    }
}
