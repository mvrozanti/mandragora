package ac.mvr.phone.logic

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class PendingTest {

    private fun sent(id: Long, text: String, at: Long = 0, session: String = "s", seen: Set<String> = emptySet()) =
        Pending(id, session, text, at, seen, queued = false)

    @Test
    fun aMessageTakenInLeavesThePendingList() {
        val left = stillPending(listOf(sent(1, "fix the  bug")), "s", listOf("u1" to "fix the bug"), 10, emptySet())
        assertTrue(left.isEmpty())
    }

    @Test
    fun anOlderTurnWithTheSameWordsDoesNotCount() {
        val left = stillPending(listOf(sent(1, "continue", seen = setOf("u1"))), "s", listOf("u1" to "continue"), 10, emptySet())
        assertEquals(listOf(1L), left.map { it.id })
    }

    @Test
    fun oneTurnSettlesOnlyOneOfTwoIdenticalMessages() {
        val both = listOf(sent(1, "continue", at = 1), sent(2, "continue", at = 2))
        val left = stillPending(both, "s", listOf("u9" to "continue"), 10, emptySet())
        assertEquals(listOf(2L), left.map { it.id })
    }

    @Test
    fun twoTurnsSettleBoth() {
        val both = listOf(sent(1, "continue", at = 1), sent(2, "continue", at = 2))
        val left = stillPending(both, "s", listOf("u8" to "continue", "u9" to "continue"), 10, emptySet())
        assertTrue(left.isEmpty())
    }

    @Test
    fun aMessageQueuedBehindALongTurnOutlivesTheStaleLimit() {
        val old = sent(1, "next", at = 0)
        val late = PENDING_STALE_MS + 1
        assertEquals(1, stillPending(listOf(old), "s", emptyList(), late, setOf("s")).size)
        assertTrue(stillPending(listOf(old), "s", emptyList(), late, emptySet()).isEmpty())
    }

    @Test
    fun anotherSessionsMessageWaitsForItsOwnTranscript() {
        val other = sent(1, "hello", session = "t")
        assertEquals(1, stillPending(listOf(other), "s", listOf("u1" to "hello"), 10, emptySet()).size)
        assertTrue(stillPending(listOf(other), "s", emptyList(), PENDING_STALE_MS + 1, emptySet()).isEmpty())
    }

    @Test
    fun aStatusToldAfterThePollStartedBeatsThePoll() {
        val polled = mapOf("a" to "busy", "b" to "busy")
        val current = mapOf("c" to "busy")
        val merged = mergedStatus(polled, current, mapOf("a" to 5L, "b" to 2L, "c" to 6L), since = 3L)
        assertEquals(mapOf("b" to "busy", "c" to "busy"), merged)
    }

    @Test
    fun aPollWithNothingNewerIsTakenWhole() {
        val polled = mapOf("a" to "busy")
        assertEquals(polled, mergedStatus(polled, mapOf("z" to "busy"), mapOf("z" to 1L), since = 1L))
    }

    @Test
    fun aRestoredMessageGoesAboveWhatWasTypedSince() {
        assertEquals("first\n\nsecond", withRestored(" second ", "first"))
        assertEquals("first", withRestored("", "first "))
        assertEquals("second", withRestored("second", " "))
    }

    @Test
    fun squeezingFoldsEveryRunOfSpace() {
        assertEquals("a b c", squeezed("  a \n b\t\tc "))
    }

    @Test
    fun everyStateOfASentMessageCanBeCopied() {
        Said.entries.forEach { said -> assertEquals("copy", heldActions(said, resendable = false).first()) }
    }

    @Test
    fun aMessageStillOnItsWayOffersOnlyACopy() {
        assertEquals(listOf("copy"), heldActions(Said.SENT, resendable = true))
    }

    @Test
    fun aQueuedMessageCanBeTakenBackToEdit() {
        assertEquals(listOf("copy", "edit"), heldActions(Said.QUEUED, resendable = true))
    }

    @Test
    fun aTakenMessageOffersResendOnlyWhenItStopped() {
        assertEquals(listOf("copy", "edit"), heldActions(Said.TAKEN, resendable = false))
        assertEquals(listOf("copy", "edit", "resend"), heldActions(Said.TAKEN, resendable = true))
    }
}
