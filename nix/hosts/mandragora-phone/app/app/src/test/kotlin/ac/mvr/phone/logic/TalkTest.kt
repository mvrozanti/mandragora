package ac.mvr.phone.logic

import ac.mvr.phone.net.CodeEntry
import ac.mvr.phone.net.CodeMessage
import ac.mvr.phone.net.CodePart
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class TalkTest {

    private fun entry(id: String, role: String, text: String? = null, tool: Boolean = false): CodeEntry {
        val parts = buildList {
            if (tool) add(CodePart("$id-t", id, type = "tool", tool = "Bash"))
            if (text != null) add(CodePart("$id-x", id, type = "text", text = text))
        }
        return CodeEntry(CodeMessage(id, role = role), parts)
    }

    private fun feed(ear: EndOfSpeech, levels: List<Int>, from: Long = 0): Pair<Heard, Long> {
        var now = from
        var last = Heard.LISTENING
        for (level in levels) {
            now += 100
            last = ear.feed(level, now)
            if (last != Heard.LISTENING) break
        }
        return last to now
    }

    @Test
    fun aSentenceEndsAfterAPauseAndNotBefore() {
        val ear = EndOfSpeech(quietMs = 1_500)
        assertEquals(Heard.LISTENING, feed(ear, List(10) { 200 }).first)
        val (talking, at) = feed(ear, List(20) { if (it % 4 == 3) 300 else 6_000 }, 1_000)
        assertEquals(Heard.LISTENING, talking)
        assertTrue(ear.speaking)
        val (short, later) = feed(ear, List(10) { 250 }, at)
        assertEquals(Heard.LISTENING, short)
        assertEquals(Heard.SPOKE, feed(ear, List(10) { 250 }, later).first)
    }

    @Test
    fun aClickIsNotSpeechAndSilenceGivesUp() {
        val ear = EndOfSpeech(quietMs = 1_500, giveUpMs = 3_000)
        val (heard, _) = feed(ear, listOf(0, 200, 9_000, 200) + List(40) { 200 })
        assertFalse(ear.speaking)
        assertEquals(Heard.NOTHING, heard)
    }

    @Test
    fun aNoisyRoomRaisesTheBarButAVoiceStillClearsIt() {
        val ear = EndOfSpeech(quietMs = 1_000)
        feed(ear, List(30) { 1_200 })
        val (_, at) = feed(ear, List(5) { 2_000 }, 3_000)
        assertFalse(ear.speaking)
        feed(ear, List(5) { 9_000 }, at)
        assertTrue(ear.speaking)
    }

    @Test
    fun aMonologueIsCutAtTheLongestAllowed() {
        val ear = EndOfSpeech(quietMs = 1_500, longestMs = 2_000)
        assertEquals(Heard.SPOKE, feed(ear, listOf(100) + List(40) { 8_000 }).first)
    }

    @Test
    fun whisperFillersAreNotTurns() {
        assertTrue(whisperNoise(" Obrigado. "))
        assertTrue(whisperNoise("Thanks for watching!"))
        assertTrue(whisperNoise("Legendas pela comunidade Amara.org"))
        assertTrue(whisperNoise(""))
        assertFalse(whisperNoise("obrigado, agora roda os testes"))
    }

    @Test
    fun plainDropsAccentsCaseAndPunctuation() {
        assertEquals("nao sei a opcao 3", plain("Não sei, a Opção 3!"))
    }

    private val permission = listOf("Yes", "Yes, and don't ask again for git commands", "No, and tell Claude what to do differently (esc)")

    @Test
    fun numbersAndOrdinalsPickInBothLanguages() {
        assertEquals(Pick.Option(1), pickSpoken("A segunda.", permission))
        assertEquals(Pick.Option(0), pickSpoken("opção um", permission))
        assertEquals(Pick.Option(2), pickSpoken("Option three", permission))
        assertEquals(Pick.Option(1), pickSpoken("2", permission))
        assertEquals(Pick.Unknown, pickSpoken("a quinta", permission))
    }

    @Test
    fun yesAndNoFindTheOptionsThatStartWithThem() {
        assertEquals(Pick.Option(0), pickSpoken("Sim, pode.", permission))
        assertEquals(Pick.Option(2), pickSpoken("não", permission))
        assertEquals(Pick.Cancel, pickSpoken("não", listOf("Postgres", "SQLite")))
        assertEquals(Pick.Unknown, pickSpoken("sim", listOf("Postgres", "SQLite")))
        assertEquals(Pick.Option(0), pickSpoken("yes", listOf("Submit answers", "Cancel")))
    }

    @Test
    fun anOptionsOwnWordsPickItAndTheLongestWins() {
        val labels = listOf("Postgres", "Postgres with replicas (Recommended)", "SQLite")
        assertEquals(Pick.Option(2), pickSpoken("vamos de SQLite", labels))
        assertEquals(Pick.Option(1), pickSpoken("postgres with replicas please", labels))
        assertEquals(Pick.Option(0), pickSpoken("Postgres.", labels))
    }

    @Test
    fun cancelWordsCancelOnlyInAShortAnswer() {
        assertEquals(Pick.Cancel, pickSpoken("cancela", permission))
        assertEquals(Pick.Unknown, pickSpoken("eu não quero cancelar nada disso agora não", listOf("A", "B")))
    }

    @Test
    fun theReplyIsTheLastWordsAfterTheNewPrompt() {
        val old = listOf(entry("u1", "user", "oi"), entry("a1", "assistant", "olá"))
        val seen = old.map { it.info.id }.toSet()
        assertNull(replyAfter(old, seen))
        val asked = old + entry("u2", "user", "roda os testes")
        assertNull(replyAfter(asked, seen))
        val working = asked + entry("a2", "assistant", "Vou rodar.", tool = true) + entry("a3", "assistant", tool = true)
        assertEquals("Vou rodar.", replyAfter(working, seen))
        val done = working + entry("a4", "assistant", "Passaram todos.")
        assertEquals("Passaram todos.", replyAfter(done, seen))
    }

    @Test
    fun aTurnWithWordsSettlesSoonerThanOneWithout() {
        assertFalse(turnOver(SETTLE_MS - 1, hasReply = true))
        assertTrue(turnOver(SETTLE_MS, hasReply = true))
        assertFalse(turnOver(SETTLE_MS, hasReply = false))
        assertTrue(turnOver(SETTLE_WITHOUT_REPLY_MS, hasReply = false))
    }

    @Test
    fun markdownIsReadAsSentences() {
        val reply = """
            ## Resultado
            Rodei os **testes** em `tests/` e [o log](https://x.y/z) está aqui:
            ```
            pytest -q
            ```
            | a | b |
            |---|---|
            - 12 passaram
            - nenhum falhou → tudo verde
            Veja https://example.com/run
        """.trimIndent()
        assertEquals("Resultado. Rodei os testes em tests/ e o log está aqui: 12 passaram. nenhum falhou, tudo verde. Veja.", speakable(reply, "rest"))
    }

    @Test
    fun colourMarkersAreNotRead() {
        val reply = "⟦n:Os testes passaram.⟧ ⟦d:Rodei `pytest -q` em tests/.⟧\n\n⟦a:Rode ⟦c:`phone-push`⟧ quando quiser.⟧"
        assertEquals("Os testes passaram. Rodei pytest -q em tests/. Rode phone-push quando quiser.", speakable(reply, "rest"))
    }

    @Test
    fun aLongReplyStopsAtASentenceAndPointsToTheScreen() {
        val long = List(100) { "Frase número $it." }.joinToString(" ")
        val spoken = speakable(long, "O resto está na tela.")
        assertTrue(spoken.length < 1_300)
        assertTrue(spoken.endsWith(". O resto está na tela."))
    }

    @Test
    fun aDialogIsReadAsItsQuestionThenNumberedOptions() {
        val pt = Phrases("pt")
        assertEquals(
            "Qual banco? Opção 1: Postgres, recomendada. Opção 2: SQLite.",
            askAloud("Qual banco?", listOf("Postgres (Recommended)", "SQLite"), pt),
        )
        assertEquals("Option 1: Yes. Option 2: No.", askAloud("", listOf("Yes", "No"), Phrases("en")))
        assertEquals("Do it. Option 1: A.", askAloud("Do it", listOf("A"), Phrases("en")))
        assertEquals("Pronto.", pt.done)
        assertEquals("Done.", Phrases("en").done)
    }

    @Test
    fun theVoiceNoteRidesOnItsOwnLine() {
        val body = spokenPrompt("  roda os testes ")
        assertEquals("roda os testes", body.lines().first())
        assertTrue(voiceLine(body.lines().last()))
        assertFalse(voiceLine("roda os testes"))
    }
}
