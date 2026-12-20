package ac.mvr.phone.logic

import ac.mvr.phone.net.InboxItem
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale

/** What a message says in one line: its title, unless the title only repeats where it came from. */
fun InboxItem.headline(): String =
    if (title.isBlank() || title.equals(source, ignoreCase = true)) text.lineSequence().first().trim() else title

fun InboxItem.body(): String =
    if (title.isBlank() || title.equals(source, ignoreCase = true)) text.substringAfter('\n', "").trim() else text.trim()

/** One line of the inbox: a lone message, or one episode of messages about the same thing, oldest first. */
data class InboxRow(val items: List<InboxItem>) {
    val newest: InboxItem get() = items.last()
    val ids: List<Long> get() = items.map { it.id }

    /** Still needs you: its newest message is open and, if the sender repeats it, the repeats have not stopped. */
    fun open(now: Double): Boolean {
        val thread = newest.thread() ?: return false
        return thread.open && (thread.repeats == null || now - newest.ts < thread.repeats * 2)
    }
}

data class InboxPage(val open: List<InboxRow>, val days: List<Pair<LocalDate, List<InboxRow>>>) {
    val rows: List<InboxRow> get() = open + days.flatMap { it.second }
}

// A closed message ends its episode, and so does a gap that shows the repeats had stopped.
private fun continues(last: InboxItem, next: InboxItem): Boolean {
    val thread = last.thread()
    val repeats = thread?.repeats
    return thread != null && thread.open && (repeats == null || next.ts - last.ts < repeats * 2)
}

fun inboxRows(items: List<InboxItem>): List<InboxRow> {
    val runs = mutableListOf<MutableList<InboxItem>>()
    val current = HashMap<String, MutableList<InboxItem>>()
    items.filterNot { it.isWatchCopy() }.sortedBy { it.id }.forEach { item ->
        val key = item.thread()?.key
        val run = key?.let { current[it] }
        if (run != null && continues(run.last(), item)) {
            run += item
        } else {
            val fresh = mutableListOf(item)
            runs += fresh
            if (key != null) current[key] = fresh
        }
    }
    return runs.map { InboxRow(it) }.sortedByDescending { it.newest.id }
}

/** What still needs you on top, then everything else by the day of its newest message. */
fun inboxPage(items: List<InboxItem>, now: Double, zone: ZoneId): InboxPage {
    val (open, rest) = inboxRows(items).partition { it.open(now) }
    val days = rest.groupBy { Instant.ofEpochMilli((it.newest.ts * 1000).toLong()).atZone(zone).toLocalDate() }
    return InboxPage(open, days.toList())
}

fun dayLabel(day: LocalDate, today: LocalDate): String = when (day) {
    today -> "today"
    today.minusDays(1) -> "yesterday"
    else -> day.format(DateTimeFormatter.ofPattern("EEE d MMM", Locale.ENGLISH)).lowercase(Locale.ENGLISH)
}
