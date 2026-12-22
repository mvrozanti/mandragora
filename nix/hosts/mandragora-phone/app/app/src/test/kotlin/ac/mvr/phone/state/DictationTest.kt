package ac.mvr.phone.state

import ac.mvr.phone.logic.DictationPhase
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.File
import java.io.IOException

class DictationTest {
    @get:Rule
    val folder = TemporaryFolder()

    private val sent = mutableListOf<Pair<String, String>>()
    private val errors = mutableListOf<String?>()
    private var desktop: suspend (File) -> String = { it.readText() }
    private val kept: File get() = File(folder.root, "said.m4a")

    private fun dictation() = Dictation(
        CoroutineScope(Job() + Dispatchers.Unconfined), kept,
        transcribe = { desktop(it) }, deliver = { into, text -> sent += into to text }, report = { errors += it.message },
    )

    private fun clip(words: String): File = File(folder.root, "clip-${words.hashCode()}").apply { writeText(words) }

    @Test
    fun theWordsGoToTheSessionTheyWereSaidTo() {
        val dictation = dictation()
        dictation.hear(clip("oi"), "s1")
        assertEquals(listOf("s1" to "oi"), sent)
        assertEquals(DictationPhase.IDLE, dictation.phase.value)
        assertFalse(kept.exists())
    }

    @Test
    fun aRecordingTheDesktopFailsOnIsKeptAndSentByTryingAgain() {
        desktop = { throw IOException("503 /api/transcribe") }
        val dictation = dictation()
        dictation.hear(clip("dois minutos"), "s1")
        assertEquals(DictationPhase.KEPT, dictation.phase.value)
        assertEquals(listOf<String?>("503 /api/transcribe"), errors)
        assertTrue(sent.isEmpty())
        desktop = { it.readText() }
        dictation.send("s2")
        assertEquals(listOf("s2" to "dois minutos"), sent)
        assertEquals(DictationPhase.IDLE, dictation.phase.value)
    }

    @Test
    fun aRecordingOutlivesTheApp() {
        desktop = { throw IOException("away") }
        dictation().hear(clip("guarda"), "s1")
        desktop = { it.readText() }
        val restarted = dictation()
        assertEquals(DictationPhase.KEPT, restarted.phase.value)
        restarted.send("s2")
        assertEquals(listOf("s2" to "guarda"), sent)
    }

    @Test
    fun droppingEndsAHungTranscriptionAtOnce() {
        val never = CompletableDeferred<String>()
        desktop = { never.await() }
        val dictation = dictation()
        dictation.hear(clip("esquece"), "s1")
        assertEquals(DictationPhase.HEARING, dictation.phase.value)
        dictation.drop()
        assertEquals(DictationPhase.IDLE, dictation.phase.value)
        never.complete("esquece")
        assertTrue(sent.isEmpty())
        assertTrue(errors.isEmpty())
        assertFalse(kept.exists())
    }

    @Test
    fun aTurnHandedOverByVoiceModeWaitsToBeSent() {
        val dictation = dictation()
        dictation.keep(clip("da voz"))
        assertEquals(DictationPhase.KEPT, dictation.phase.value)
        assertTrue(sent.isEmpty())
        dictation.send("s1")
        assertEquals(listOf("s1" to "da voz"), sent)
    }

    @Test
    fun aRoomWithNobodySpeakingSendsNothing() {
        desktop = { "" }
        val dictation = dictation()
        dictation.hear(clip("x"), "s1")
        assertTrue(sent.isEmpty())
        assertEquals(listOf<String?>("heard nothing"), errors)
        assertEquals(DictationPhase.IDLE, dictation.phase.value)
    }
}
