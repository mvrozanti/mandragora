package ac.mvr.phone.logic

import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.delay
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

private const val WAIT = 60L

class GraceTest {
    @Test
    fun nothingIsSentUntilTheWaitIsOver() = runBlocking {
        val sent = ArrayList<String>()
        val grace = Grace(this, WAIT)
        grace.start("a") { sent += "a" }
        assertEquals(setOf("a"), grace.until.value.keys)
        delay(WAIT / 3)
        assertTrue(sent.isEmpty())
        delay(WAIT * 2)
        assertEquals(listOf("a"), sent)
        assertTrue(grace.until.value.isEmpty())
    }

    @Test
    fun undoInsideTheWaitSendsNothingAndTheKeyCanStartAgain() = runBlocking {
        val sent = ArrayList<String>()
        val grace = Grace(this, WAIT)
        grace.start("a") { sent += "first" }
        grace.undo("a")
        assertTrue(grace.until.value.isEmpty())
        grace.start("a") { sent += "second" }
        delay(WAIT * 3)
        assertEquals(listOf("second"), sent)
    }

    @Test
    fun aSecondTapNeitherSendsTwiceNorRestartsTheWait() = runBlocking {
        val sent = ArrayList<String>()
        val grace = Grace(this, WAIT)
        grace.start("a") { sent += "a" }
        val until = grace.until.value
        grace.start("a") { sent += "again" }
        assertEquals(until, grace.until.value)
        delay(WAIT * 3)
        assertEquals(listOf("a"), sent)
    }

    @Test
    fun undoAfterTheWaitDoesNotCancelWhatIsBeingSent() = runBlocking {
        val sent = ArrayList<String>()
        val answer = CompletableDeferred<Unit>()
        val grace = Grace(this, WAIT)
        grace.start("a") {
            answer.await()
            sent += "a"
        }
        delay(WAIT * 2)
        grace.undo("a")
        assertEquals(setOf("a"), grace.until.value.keys)
        answer.complete(Unit)
        delay(WAIT)
        assertEquals(listOf("a"), sent)
        assertTrue(grace.until.value.isEmpty())
    }

    @Test
    fun undoingOneKeyLeavesTheOthersCounting() = runBlocking {
        val sent = ArrayList<String>()
        val grace = Grace(this, WAIT)
        grace.start("a") { sent += "a" }
        grace.start("b") { sent += "b" }
        grace.undo("a")
        delay(WAIT * 3)
        assertEquals(listOf("b"), sent)
    }
}
