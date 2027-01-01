package ac.mvr.phone.logic

const val MIC_RATE = 48_000

// 10 ms of 16-bit mono: small enough to fit a tailnet packet whole.
const val MIC_FRAMES = MIC_RATE / 100
const val MIC_FRAME_BYTES = MIC_FRAMES * 2

private const val HEADER_BYTES = 12
private const val VERSION_2 = 0x80
private const val PAYLOAD_TYPE = 96
private const val BYTE_BITS = 8
private const val COPY_AFTER = 10

// Turns the microphone's sound, 10 ms at a time, into RTP packets for the
// desktop. Each packet goes out a second time 100 ms later: the desktop puts
// packets where their timestamp says, so the copy fills the hole when the
// first one is lost and changes nothing when it is not.
class Rtp(private val ssrc: Int, private var sequence: Int, private var timestamp: Int) {
    private val waiting = ArrayDeque<ByteArray>()

    // The packets to send now that [pcm] (little-endian samples) was recorded.
    fun next(pcm: ByteArray): List<ByteArray> {
        val packet = ByteArray(HEADER_BYTES + pcm.size)
        packet[0] = VERSION_2.toByte()
        packet[1] = PAYLOAD_TYPE.toByte()
        packet.put(2, sequence, 2)
        packet.put(4, timestamp, 4)
        packet.put(8, ssrc, 4)
        // RTP carries samples high byte first.
        for (at in 0 until pcm.size - 1 step 2) {
            packet[HEADER_BYTES + at] = pcm[at + 1]
            packet[HEADER_BYTES + at + 1] = pcm[at]
        }
        sequence += 1
        timestamp += pcm.size / 2
        waiting.addLast(packet)
        return if (waiting.size > COPY_AFTER) listOf(packet, waiting.removeFirst()) else listOf(packet)
    }
}

private fun ByteArray.put(at: Int, value: Int, bytes: Int) {
    for (i in 0 until bytes) this[at + i] = (value ushr (BYTE_BITS * (bytes - 1 - i))).toByte()
}
