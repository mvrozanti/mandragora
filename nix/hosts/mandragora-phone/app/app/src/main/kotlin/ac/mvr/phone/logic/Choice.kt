package ac.mvr.phone.logic

import ac.mvr.phone.net.ScreenOption

data class Choice(val label: String, val recommended: Boolean)

private val RECOMMENDED = Regex("""\s*\(recommended\)""", RegexOption.IGNORE_CASE)
private val ESCAPE_HINT = Regex("""\s*\(esc\)\s*$""", RegexOption.IGNORE_CASE)
private val TYPE_SOMETHING = Regex("""^type something( else)?\.?$""", RegexOption.IGNORE_CASE)

const val OWN_ANSWER = "write my own answer"

fun choiceOf(raw: String): Choice {
    val plain = raw.replace(RECOMMENDED, "").replace(ESCAPE_HINT, "").trim()
    return Choice(if (TYPE_SOMETHING.matches(plain)) OWN_ANSWER else plain, RECOMMENDED.containsMatchIn(raw))
}

fun stepLabel(label: String, index: Int, count: Int): String = if (index == count - 1) "review" else label

/** What the forward button of a stepped question says, or null on the review, which has its own. A lone question with something picked has no review. */
fun nextLabel(step: Int, count: Int, straight: Boolean = false): String? = when {
    count == 0 -> "next"
    step == count - 1 -> null
    straight -> "submit"
    step == count - 2 -> "review"
    else -> "next"
}

fun submitKey(options: List<Pair<String, String>>): String? =
    options.firstOrNull { (_, label) -> label.startsWith("submit", ignoreCase = true) }?.first ?: options.firstOrNull()?.first

fun ownAnswerSeed(shown: String, typed: String): String = shown.ifEmpty { typed }

/** Whether the words in the open answer field still have to be sent. Emptying it drops an answer from a multiple choice; a single choice always needs one. */
fun unsent(typed: String, held: String, multiple: Boolean): Boolean = typed.trim() != held && (multiple || typed.isNotBlank())

/** The row whose answer field is open with words the desktop does not have yet. */
fun unsavedRow(options: List<ScreenOption>, open: String?, typed: String, multiple: Boolean): ScreenOption? =
    options.firstOrNull { it.key == open && unsent(typed, it.value, multiple) }

/** A single choice needs a pick; a multiple choice may stay empty, which answers "none of these". */
fun complete(multiple: List<Boolean>, picks: List<List<String>>): Boolean = multiple.indices.all { multiple[it] || picks.getOrElse(it) { emptyList() }.isNotEmpty() }

/** The picks once an own answer is typed: it replaces the one typed before, and on a single choice everything else too. */
fun withOwn(now: List<String>, offered: List<String>, said: String, multiple: Boolean): List<String> =
    (if (multiple) now.filter { it in offered } else emptyList()) + listOf(said.trim()).filter { it.isNotEmpty() }

fun toggled(now: List<String>, label: String, multiple: Boolean): List<String> = when {
    !multiple -> listOf(label)
    label in now -> now - label
    else -> now + label
}
