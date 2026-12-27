package ac.mvr.phone.logic

import ac.mvr.phone.net.MailFolder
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

/** What the app knows one file of one message by. */
fun mailFileKey(id: String, part: String): String = "mail:$id:$part"

/** What a file in a message is called: a picture in the text often has no name, and other apps go by the ending. */
fun mailFileName(name: String, type: String, ending: String?): String {
    val base = name.trim().ifEmpty { if (type.startsWith("image/")) "image" else "file" }
    return if (fileEnding(base).isEmpty() && ending != null) "$base.$ending" else base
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

/** One folder in the sidebar: its own unread plus its children's, and whether it is a real box or just a branch. */
data class MailFolderNode(val name: String, val folder: String, val unread: Int, val isFolder: Boolean, val children: List<MailFolderNode>)

/** The flat "A.B.C" folder names as a tree; a parent's unread is its own plus its children's. */
fun mailFolderTree(folders: List<MailFolder>): List<MailFolderNode> {
    class Branch { val children = linkedMapOf<String, Branch>() }
    val root = Branch()
    val own = folders.associate { it.name to it.unread }
    for (folder in folders) {
        var branch = root
        for (part in folder.name.split('.')) branch = branch.children.getOrPut(part) { Branch() }
    }
    fun build(name: String, full: String, branch: Branch): MailFolderNode {
        val children = branch.children.map { (child, next) -> build(child, "$full.$child", next) }.sortedBy { it.name.lowercase() }
        return MailFolderNode(name, full, (own[full] ?: 0) + children.sumOf { it.unread }, full in own, children)
    }
    return root.children.map { (name, branch) -> build(name, name, branch) }.sortedBy { it.name.lowercase() }
}

/** The list, unread first, then the rest under one day each, newest day first. */
data class MailRows(val unread: List<MailMessage>, val days: List<Pair<LocalDate, List<MailMessage>>>)

fun mailRows(messages: List<MailMessage>, zone: ZoneId): MailRows {
    val (unread, read) = messages.sortedByDescending { it.date }.partition { it.unread }
    return MailRows(unread, read.groupBy { mailDay(it.date, zone) }.toList())
}
