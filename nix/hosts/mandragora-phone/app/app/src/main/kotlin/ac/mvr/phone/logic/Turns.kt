package ac.mvr.phone.logic

import ac.mvr.phone.net.CodeEntry
import ac.mvr.phone.net.CodePart

const val ABORTED = "MessageAbortedError"

fun said(entry: CodeEntry): String =
    entry.parts.filter { it.type == "text" && !it.synthetic && !it.ignored }.mapNotNull { it.text }.joinToString("\n")

fun opensTurn(entry: CodeEntry): Boolean = entry.info.role == "user" && said(entry).isNotBlank()

fun before(entries: List<CodeEntry>, messageId: String?): List<CodeEntry> {
    val at = if (messageId == null) -1 else entries.indexOfFirst { it.info.id == messageId }
    return if (at < 0) entries else entries.subList(0, at)
}

fun turnOpeners(entries: List<CodeEntry>): Map<String, CodeEntry> {
    val openers = HashMap<String, CodeEntry>()
    var last: CodeEntry? = null
    entries.forEach { entry ->
        if (opensTurn(entry)) last = entry
        else if (entry.info.role != "user") last?.let { openers[entry.info.id] = it }
    }
    return openers
}

class Stops(val resend: Map<String, String>, val chips: Map<String, String>)

fun stoppedTurns(entries: List<CodeEntry>, settled: Boolean): Stops {
    val resend = HashMap<String, String>()
    val chips = HashMap<String, String>()
    var last: CodeEntry? = null
    var answered = false
    entries.forEach { entry ->
        if (entry.info.role == "user") {
            if (opensTurn(entry)) {
                last = entry
                answered = false
                chips.clear()
            }
        } else {
            if (entry.parts.isNotEmpty()) answered = true
            if (entry.info.error?.name == ABORTED) last?.let { user ->
                resend[user.info.id] = said(user)
                chips[entry.info.id] = said(user)
            }
        }
    }
    val tail = last
    if (settled && tail != null && !answered && chips.isEmpty()) {
        resend[tail.info.id] = said(tail)
        chips[tail.info.id] = said(tail)
    }
    return Stops(resend, chips)
}

sealed interface Shown {
    val key: String
}

class ShownEntry(val entry: CodeEntry, val parts: List<CodePart>, val tail: Boolean, override val key: String) : Shown

class ShownCalls(val parts: List<CodePart>, val squashed: Boolean, override val key: String) : Shown

// An answered question stays out of the folded calls so it can be tapped and answered again;
// so do files sent to the user, which are there to be opened.
fun isCall(part: CodePart) = (part.type == "tool" && !isQuestion(part) && !isSentFiles(part)) || part.type == "reasoning"

fun squashCalls(entries: List<CodeEntry>): List<Shown> {
    val out = ArrayList<Shown>()
    val run = ArrayList<CodePart>()
    fun flush() {
        if (run.isEmpty()) return
        out += ShownCalls(run.toList(), run.count { it.type == "tool" } >= 2, "calls:" + run.first().id)
        run.clear()
    }
    entries.forEach { entry ->
        if (entry.info.role == "user") {
            flush()
            out += ShownEntry(entry, entry.parts, true, entry.info.id)
            return@forEach
        }
        val piece = ArrayList<CodePart>()
        var pieces = 0
        fun cut() {
            if (piece.isEmpty()) return
            out += ShownEntry(entry, piece.toList(), false, entry.info.id + ":" + pieces++)
            piece.clear()
        }
        entry.parts.forEach { part ->
            when {
                isCall(part) -> { cut(); run += part }
                part.type == "text" && (part.ignored || part.text.isNullOrBlank()) -> Unit
                else -> { flush(); piece += part }
            }
        }
        cut()
        if (entry.info.error != null) {
            flush()
            out += ShownEntry(entry, emptyList(), true, entry.info.id + ":end")
        }
    }
    flush()
    return out
}

data class Pin(val key: Any, val index: Int)

fun replyPin(lead: Int, pending: List<Pair<String, Boolean>>, busy: Boolean, entries: List<CodeEntry>, shown: List<Shown>?): Pin? {
    val sent = pending.indexOfLast { (_, queued) -> !queued }
    if (sent >= 0) return Pin(pending[sent].first, lead + pending.lastIndex - sent)
    val rows = shown?.asReversed()?.map { (it as? ShownEntry)?.entry to it.key } ?: entries.asReversed().map { it to it.info.id }
    val at = rows.indexOfFirst { (entry, _) -> entry != null && opensTurn(entry) }
    return if (at < 0) null else Pin(rows[at].second, lead + pending.size + (if (busy) 1 else 0) + at)
}
