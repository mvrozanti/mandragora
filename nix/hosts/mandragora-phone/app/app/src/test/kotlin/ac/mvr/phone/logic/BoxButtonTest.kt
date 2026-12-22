package ac.mvr.phone.logic

import org.junit.Assert.assertEquals
import org.junit.Test

class BoxButtonTest {
    private val yesNo = listOf(true, false)

    // 2026-12-22: a stuck transcription took the message box away in every session.
    @Test
    fun wordsInTheBoxCanAlwaysBeSent() {
        for (dictating in DictationPhase.entries) for (talking in yesNo) for (busy in yesNo) {
            assertEquals(BoxButton.SEND, boxButton(recording = false, empty = false, dictating, talking, busy))
        }
    }

    @Test
    fun anEmptyBoxOffersWhatIsNext() {
        fun button(dictating: DictationPhase = DictationPhase.IDLE, talking: Boolean = false, busy: Boolean = false, recording: Boolean = false) =
            boxButton(recording, empty = true, dictating, talking, busy)
        assertEquals(BoxButton.MIC, button())
        assertEquals(BoxButton.STOP, button(busy = true))
        assertEquals(BoxButton.NONE, button(talking = true, busy = true))
        assertEquals(BoxButton.WAIT, button(DictationPhase.HEARING))
        assertEquals(BoxButton.RETRY, button(DictationPhase.KEPT, busy = true))
        assertEquals(BoxButton.DONE, button(recording = true))
    }
}
