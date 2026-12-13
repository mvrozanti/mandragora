package ac.mvr.phone.logic

const val PENDING_STALE_MS = 15 * 60_000L
private const val PENDING_KEY = 40

data class Pending(val id: Long, val sessionId: String, val text: String, val at: Long, val seen: Set<String>, val queued: Boolean)

fun squeezed(text: String): String = text.replace(Regex("\\s+"), " ").trim()

fun stillPending(pending: List<Pending>, session: String, users: List<Pair<String, String>>, now: Long, busy: Set<String>): List<Pending> {
    val taken = HashSet<String>()
    return pending.sortedBy { it.at }.filter { sent ->
        if (sent.sessionId != session) return@filter now - sent.at <= PENDING_STALE_MS || sent.sessionId in busy
        val key = squeezed(sent.text).take(PENDING_KEY)
        val took = users.firstOrNull { (id, text) -> id !in sent.seen && id !in taken && text.contains(key) }
        if (took != null) {
            taken += took.first
            return@filter false
        }
        now - sent.at <= PENDING_STALE_MS || sent.sessionId in busy
    }
}

fun <S> mergedStatus(polled: Map<String, S>, current: Map<String, S>, told: Map<String, Long>, since: Long): Map<String, S> {
    val newer = told.filterValues { it > since }.keys
    return polled.filterKeys { it !in newer } + current.filterKeys { it in newer }
}

fun withRestored(draft: String, restored: String): String =
    listOf(restored.trim(), draft.trim()).filter { it.isNotEmpty() }.joinToString("\n\n")

// Where a message the operator wrote stands: taken into the transcript, sent
// and not yet seen there, or queued behind a busy turn.
enum class Said { TAKEN, SENT, QUEUED }

fun heldActions(said: Said, resendable: Boolean): List<String> = buildList {
    add("copy")
    if (said != Said.SENT) add("edit")
    if (said == Said.TAKEN && resendable) add("resend")
}
