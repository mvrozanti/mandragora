package ac.mvr.phone.logic

import ac.mvr.phone.net.MailFolder
import ac.mvr.phone.net.MailMessage
import ac.mvr.phone.net.MailState
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.util.Locale

/** Unread across the folders the user picked; nothing picked means every folder (Junk is already out). */
fun MailState.countUnread(selected: Set<String>): Int =
    if (selected.isEmpty()) folders.sumOf { it.unread } else folders.filter { it.name in selected }.sumOf { it.unread }

/** The picked folders that still exist, in the bridge's order; empty selection returns them all. */
fun MailState.selectedFolders(selected: Set<String>): List<MailFolder> =
    if (selected.isEmpty()) folders else folders.filter { it.name in selected }

/** Only the messages in a picked folder are listed; nothing picked lists every folder, and Junk never shows. */
fun MailState.visibleMessages(selected: Set<String>): List<MailMessage> =
    if (selected.isEmpty()) messages else messages.filter { it.folder in selected }

/** Reply subject: "Re: " once, whatever the original casing or spacing. */
fun replySubject(subject: String): String {
    val base = subject.trim()
    val stripped = if (base.startsWith("Re:", ignoreCase = true)) base.substring(3).trimStart() else base
    return "Re: $stripped"
}

/** The replied-to message, quoted one "> " line at a time. */
fun quoteText(from: String, body: String): String {
    val sender = from.trim().ifEmpty { "the sender" }
    val quoted = body.trimEnd().lineSequence().joinToString("\n") { "> $it" }
    return "On this message, $sender wrote:\n$quoted"
}

/** The list, unread first, then the rest under one day each, newest day first. */
data class MailRows(val unread: List<MailMessage>, val days: List<Pair<LocalDate, List<MailMessage>>>)

fun mailRows(messages: List<MailMessage>, zone: ZoneId): MailRows {
    val (unread, read) = messages.partition { it.unread }
    val days = read.groupBy { Instant.ofEpochMilli((it.date * 1000).toLong()).atZone(zone).toLocalDate() }
        .toList().sortedByDescending { it.first }
    return MailRows(unread.sortedByDescending { it.date }, days)
}

/** Short time for a message: clock time today, weekday this week, day-month older. */
fun mailWhen(epoch: Double, today: LocalDate, zone: ZoneId): String {
    val dt = Instant.ofEpochMilli((epoch * 1000).toLong()).atZone(zone)
    val day = dt.toLocalDate()
    return when {
        day == today -> dt.format(DateTimeFormatter.ofPattern("HH:mm"))
        day.isAfter(today.minusDays(7)) -> dt.format(DateTimeFormatter.ofPattern("EEE", Locale.ENGLISH))
        else -> dt.format(DateTimeFormatter.ofPattern("d MMM", Locale.ENGLISH))
    }
}

/** Human age of the last sync, or "not synced yet" when there never was one. */
fun mailSyncAge(syncedAt: Double?, now: Long): String {
    val at = syncedAt ?: return "not synced yet"
    val minutes = ((now / 1000.0 - at) / 60).toLong().coerceAtLeast(0)
    return when {
        minutes < 1 -> "synced just now"
        minutes < 60 -> "synced ${minutes}m ago"
        else -> "synced ${minutes / 60}h ago"
    }
}
