package ac.mvr.phone.logic

import ac.mvr.phone.net.CodePart
import ac.mvr.phone.net.ToolState
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class AskedTest {

    private fun obj(text: String): JsonObject = Json.parseToJsonElement(text).jsonObject

    private val claudeInput = obj(
        """{"questions": [
            {"question": "Which?", "header": "Color", "multiSelect": false, "options": [{"label": "Red", "description": "warm"}, {"label": "Blue"}]},
            {"question": "Extras?", "multiSelect": true, "options": [{"label": "Salt"}, {"label": "Pepper"}]}
        ]}""",
    )

    private fun part(tool: String, status: String = "completed", input: JsonObject? = claudeInput, metadata: JsonObject? = null) =
        CodePart(id = "t1", messageID = "m", type = "tool", tool = tool, state = ToolState(status = status, input = input, metadata = metadata))

    @Test
    fun bothBackendsQuestionToolsAreQuestions() {
        assertTrue(isQuestion(part("AskUserQuestion")))
        assertTrue(isQuestion(part("question")))
        assertFalse(isQuestion(part("Bash")))
        assertFalse(isCall(part("question")))
        assertTrue(isCall(part("Bash")))
    }

    @Test
    fun anAnsweredQuestionReadsItsQuestionsAndPicks() {
        val answered = answeredOf(part("AskUserQuestion", metadata = obj("""{"answers": [["Blue"], ["Salt", "Pepper"]]}""")))!!
        assertEquals(listOf("Which?", "Extras?"), answered.questions.map { it.question })
        assertEquals("Color", answered.questions[0].header)
        assertEquals("warm", answered.questions[0].options[0].description)
        assertFalse(answered.questions[0].multiple)
        assertTrue(answered.questions[1].multiple)
        assertEquals(listOf(listOf("Blue"), listOf("Salt", "Pepper")), answered.picks)
    }

    @Test
    fun opencodeSaysMultipleAndPicksMayBeUnknown() {
        val input = obj("""{"questions": [{"question": "Go?", "multiple": true, "options": [{"label": "Yes"}]}]}""")
        val answered = answeredOf(part("question", input = input))!!
        assertTrue(answered.questions[0].multiple)
        assertEquals(listOf(emptyList<String>()), answered.picks)
    }

    @Test
    fun onlyACompletedQuestionWithQuestionsCountsAsAnswered() {
        assertNull(answeredOf(part("AskUserQuestion", status = "running")))
        assertNull(answeredOf(part("AskUserQuestion", status = "error")))
        assertNull(answeredOf(part("Bash")))
        assertNull(answeredOf(part("AskUserQuestion", input = obj("""{"questions": [{"header": "no text"}]}"""))))
        assertNull(answeredOf(part("AskUserQuestion", input = null)))
    }

    @Test
    fun aCorrectionNamesTheNewAnswerAndTheOldOne() {
        assertEquals(
            "Correction to my answer: for \"Which?\" I meant \"Red\", not \"Blue\".",
            correction(listOf("Which?"), listOf(listOf("Blue")), listOf(listOf("Red"))),
        )
        assertEquals(
            "Correction to my answer: for \"Which?\" I meant \"Red\".",
            correction(listOf("Which?"), listOf(emptyList()), listOf(listOf("Red"))),
        )
    }

    @Test
    fun severalChangedAnswersAreListedAndUnchangedOnesLeftOut() {
        val asked = listOf("Which?", "Extras?", "Size?")
        val before = listOf(listOf("Blue"), listOf("Salt"), listOf("Big"))
        val after = listOf(listOf("Red"), listOf("Salt", "Pepper"), listOf("Big"))
        assertEquals(
            "Correction to my answers:\n- for \"Which?\" I meant \"Red\", not \"Blue\"\n- for \"Extras?\" I meant \"Salt\" and \"Pepper\", not \"Salt\"",
            correction(asked, before, after),
        )
    }

    @Test
    fun nothingChangedSendsNothing() {
        assertNull(correction(listOf("Which?"), listOf(listOf("Blue")), listOf(listOf("Blue"))))
        assertNull(correction(listOf("Extras?"), listOf(emptyList()), listOf(emptyList())))
    }

    @Test
    fun takingEveryTickOffIsACorrectionToo() {
        assertEquals(
            "Correction to my answer: for \"Extras?\" I meant none of them, not \"Salt\".",
            correction(listOf("Extras?"), listOf(listOf("Salt")), listOf(emptyList())),
        )
    }
}
