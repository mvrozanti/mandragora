package ac.mvr.phone.logic

import ac.mvr.phone.net.CodePart
import ac.mvr.phone.net.QuestionInfo
import ac.mvr.phone.net.QuestionOption
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.booleanOrNull
import kotlinx.serialization.json.contentOrNull

private val QUESTION_TOOLS = setOf("AskUserQuestion", "question")

fun isQuestion(part: CodePart): Boolean = part.type == "tool" && part.tool in QUESTION_TOOLS

/** A question the agent asked and got an answer to: what was asked, and what was picked for each question (empty when unknown). */
class Answered(val questions: List<QuestionInfo>, val picks: List<List<String>>)

private fun JsonElement?.text(): String? = (this as? JsonPrimitive)?.takeIf { it.isString }?.contentOrNull

private fun JsonElement?.list(): List<JsonElement> = (this as? JsonArray).orEmpty()

private fun questionOf(item: JsonObject): QuestionInfo? {
    val question = item["question"].text()?.takeIf { it.isNotBlank() } ?: return null
    val options = item["options"].list().mapNotNull { option ->
        (option as? JsonObject)?.let { o -> o["label"].text()?.let { QuestionOption(it, o["description"].text().orEmpty()) } }
    }
    val multiple = (item["multiSelect"] as? JsonPrimitive)?.booleanOrNull ?: (item["multiple"] as? JsonPrimitive)?.booleanOrNull ?: false
    return QuestionInfo(question, item["header"].text().orEmpty(), options, multiple)
}

fun answeredOf(part: CodePart): Answered? {
    val state = part.state?.takeIf { isQuestion(part) && it.status == "completed" }
    val questions = state?.input?.get("questions").list().mapNotNull { (it as? JsonObject)?.let(::questionOf) }
    if (state == null || questions.isEmpty()) return null
    val held = state.metadata?.get("answers").list()
    return Answered(questions, questions.indices.map { index -> held.getOrNull(index).list().mapNotNull { it.text() } })
}

private fun quoted(picks: List<String>): String = picks.joinToString(" and ") { "\"$it\"" }

/** The message that tells the agent an answer changed, or null when nothing did. */
fun correction(questions: List<String>, before: List<List<String>>, after: List<List<String>>): String? {
    val lines = questions.indices.mapNotNull { index ->
        val was = before.getOrElse(index) { emptyList() }
        val now = after.getOrElse(index) { emptyList() }
        when {
            now == was -> null
            now.isEmpty() -> "for \"${questions[index]}\" I meant none of them, not ${quoted(was)}"
            was.isEmpty() -> "for \"${questions[index]}\" I meant ${quoted(now)}"
            else -> "for \"${questions[index]}\" I meant ${quoted(now)}, not ${quoted(was)}"
        }
    }
    return when (lines.size) {
        0 -> null
        1 -> "Correction to my answer: ${lines.single()}."
        else -> "Correction to my answers:\n" + lines.joinToString("\n") { "- $it" }
    }
}
