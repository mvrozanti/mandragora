package ac.mvr.phone.logic

import android.media.AudioManager
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class AlarmTest {
    @Test
    fun `only vibrate keeps the siren quiet`() {
        assertTrue(sirenSounds(AudioManager.RINGER_MODE_NORMAL))
        assertTrue(sirenSounds(AudioManager.RINGER_MODE_SILENT))
        assertFalse(sirenSounds(AudioManager.RINGER_MODE_VIBRATE))
    }

    @Test
    fun `the server is followed while the desktop is away or the siren sounds`() {
        assertFalse(alarmFollows(ringing = false, deskLive = true))
        assertTrue(alarmFollows(ringing = false, deskLive = false))
        assertTrue(alarmFollows(ringing = true, deskLive = true))
        assertTrue(alarmPauseMs(ringing = false, deskLive = false, misses = 0) < 1_000)
        assertEquals(300_000L, alarmPauseMs(ringing = false, deskLive = true, misses = 0))
    }

    @Test
    fun `failures back off, and less while the siren sounds`() {
        assertEquals(listOf(2_000L, 4_000L, 8_000L, 60_000L), listOf(1, 2, 3, 40).map { alarmPauseMs(false, true, it) })
        assertEquals(5_000L, alarmPauseMs(ringing = true, deskLive = false, misses = 40))
    }

    @Test
    fun `a new alarm rings and the server ending it stops it`() {
        assertEquals(AlarmMove.RING, alarmMove(active = 9, ringing = 0, accepted = 0))
        assertEquals(AlarmMove.RING, alarmMove(active = 10, ringing = 9, accepted = 0))
        assertEquals(AlarmMove.REST, alarmMove(active = 9, ringing = 9, accepted = 0))
        assertEquals(AlarmMove.STOP, alarmMove(active = 0, ringing = 9, accepted = 0))
        assertEquals(AlarmMove.REST, alarmMove(active = 0, ringing = 0, accepted = 9))
    }

    @Test
    fun `an alarm accepted while the server was away is told, not rung again`() {
        assertEquals(AlarmMove.TELL, alarmMove(active = 9, ringing = 0, accepted = 9))
        assertEquals(AlarmMove.RING, alarmMove(active = 10, ringing = 0, accepted = 9))
    }
}
