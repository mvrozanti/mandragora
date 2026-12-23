package ac.mvr.phone.logic

import ac.mvr.phone.net.MailMessage
import ac.mvr.phone.net.MailMessageDetail
import ac.mvr.phone.net.MailState
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId

private const val WIDGET_ROWS = 3
private const val WIDGET_ROWS_MAX = 8
private const val WIDGET_HEAD_DP = 60
private const val WIDGET_FOOT_DP = 28
private const val WIDGET_ROW_DP = 46

data class MailFit(val rows: Int, val footer: Boolean)

/** What a widget this tall has room for; a low one gives its footer up for a message. 0 is a launcher that has not said. */
fun mailWidgetFit(heightDp: Int): MailFit = when {
    heightDp <= 0 -> MailFit(WIDGET_ROWS, footer = true)
    (heightDp - WIDGET_HEAD_DP - WIDGET_FOOT_DP) / WIDGET_ROW_DP >= WIDGET_ROWS ->
        MailFit(((heightDp - WIDGET_HEAD_DP - WIDGET_FOOT_DP) / WIDGET_ROW_DP).coerceAtMost(WIDGET_ROWS_MAX), footer = true)
    else -> MailFit(((heightDp - WIDGET_HEAD_DP) / WIDGET_ROW_DP).coerceAtLeast(1), footer = false)
}

/** The name in `Ana Souza <ana@x.com>`, or the address when it carries none. */
fun senderName(from: String): String {
    val name = from.substringBefore('<').trim().trim('"').trim()
    return name.ifEmpty { from.trim().removePrefix("<").removeSuffix(">") }.ifEmpty { "(no sender)" }
}

/** Unread mail that arrived between two looks at the same folder; a first look, or another folder, has no news. */
fun freshMail(before: MailState?, after: MailState): List<MailMessage> {
    if (before == null || before.folder != after.folder) return emptyList()
    val newest = before.messages.maxOfOrNull { it.date } ?: 0.0
    return after.messages.filter { it.unread && it.date > newest }
}

/** Reply subject: "Re: " once, whatever the original casing or spacing. */
fun replySubject(subject: String): String {
    val base = subject.trim()
    val stripped = if (base.startsWith("Re:", ignoreCase = true)) base.substring(3).trimStart() else base
    return "Re: $stripped"
}

/** Reply-all: the reply target plus every other recipient, the sender's own address dropped, each kept once. */
fun replyAllRecipients(message: MailMessageDetail): String {
    val mine = message.self.trim().lowercase()
    return listOf(message.replyTo, message.to, message.cc)
        .flatMap { it.split(',') }
        .map { it.trim() }
        .filter { it.isNotEmpty() && !it.lowercase().contains(mine.ifEmpty { "\u0000" }) }
        .distinct()
        .joinToString(", ")
}

/** The message being answered, below room for the answer, each line behind "> ". */
fun quoteText(message: MailMessageDetail, zone: ZoneId): String {
    val quoted = message.text.trimEnd().lineSequence().joinToString("\n") { "> $it" }
    return "\n\nOn ${at(message.date, zone).say("d MMM yyyy, HH:mm")}, ${senderName(message.from)} wrote:\n$quoted"
}

/** The list, unread first, then the rest under one day each, newest day first. */
data class MailRows(val unread: List<MailMessage>, val days: List<Pair<LocalDate, List<MailMessage>>>)

fun mailRows(messages: List<MailMessage>, zone: ZoneId): MailRows {
    val (unread, read) = messages.sortedByDescending { it.date }.partition { it.unread }
    return MailRows(unread, read.groupBy { mailDay(it.date, zone) }.toList())
}
