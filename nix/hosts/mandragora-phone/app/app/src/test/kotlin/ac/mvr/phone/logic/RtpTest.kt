package ac.mvr.phone.logic

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.nio.ByteBuffer

class RtpTest {
    private fun pcm(first: Int = 0) = ByteArray(MIC_FRAME_BYTES).also { it[0] = first.toByte() }

    private fun sequence(packet: ByteArray) = ByteBuffer.wrap(packet).getShort(2).toInt() and 0xffff
    private fun timestamp(packet: ByteArray) = ByteBuffer.wrap(packet).getInt(4)

    @Test
    fun aPacketIsAnRtpHeaderAndTheSamplesHighByteFirst() {
        val sound = ByteArray(MIC_FRAME_BYTES).also { it[0] = 0x34; it[1] = 0x12; it[958] = 0x78; it[959] = 0x56 }
        val packet = Rtp(ssrc = 0x01020304, sequence = 0xABCD, timestamp = 0x11223344).next(sound).single()
        assertEquals(12 + 960, packet.size)
        val head = byteArrayOf(0x80.toByte(), 96, 0xAB.toByte(), 0xCD.toByte(), 0x11, 0x22, 0x33, 0x44, 1, 2, 3, 4)
        assertArrayEquals(head, packet.copyOf(12))
        assertArrayEquals(byteArrayOf(0x12, 0x34), packet.copyOfRange(12, 14))
        assertArrayEquals(byteArrayOf(0x56, 0x78), packet.copyOfRange(970, 972))
    }

    @Test
    fun timeMovesOnByTheSamplesSent() {
        val rtp = Rtp(1, 5, 1000)
        rtp.next(pcm())
        val second = rtp.next(pcm()).first()
        assertEquals(6 to 1480, sequence(second) to timestamp(second))
    }

    @Test
    fun theCountersWrapAround() {
        val rtp = Rtp(1, 0xffff, -240)
        rtp.next(pcm())
        val second = rtp.next(pcm()).first()
        assertEquals(0 to 240, sequence(second) to timestamp(second))
    }

    @Test
    fun everyPacketGoesOutAgainTenPacketsLater() {
        val rtp = Rtp(1, 0, 0)
        val sent = (0 until 30).map { rtp.next(pcm(it)) }
        assertTrue(sent.take(10).all { it.size == 1 })
        for (i in 10 until 30) {
            assertEquals(2, sent[i].size)
            assertArrayEquals(sent[i - 10][0], sent[i][1])
        }
    }

    @Test
    fun theLineSaysWhatTheDesktopDoes() {
        assertEquals("on · no sound arriving", micLine(false, listOf("Audacity")))
        assertEquals("on · nothing is recording", micLine(true, emptyList()))
        assertEquals("on · Audacity is recording", micLine(true, listOf("Audacity")))
        assertEquals("on · Audacity and OBS are recording", micLine(true, listOf("Audacity", "OBS")))
        assertEquals("on · 3 programs are recording", micLine(true, listOf("a", "b", "c")))
    }

    @Test
    fun aDesktopOutOfReachIsLostOnlyAfterTheLimit() {
        val contact = Contact(limitMs = 100, lastMs = 0)
        assertFalse(contact.lost(99, answered = false))
        assertFalse(contact.lost(150, answered = true))
        assertFalse(contact.lost(249, answered = false))
        assertTrue(contact.lost(250, answered = false))
    }
}
