package ac.mvr.phone.play

import ac.mvr.phone.logic.MIC_FRAME_BYTES
import ac.mvr.phone.logic.MIC_RATE
import ac.mvr.phone.logic.Rtp
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.os.Process
import java.io.IOException
import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.InetAddress
import kotlin.concurrent.thread
import kotlin.random.Random

private const val BUFFER_BYTES = MIC_FRAME_BYTES * 20
private const val MAX_SEQUENCE = 0x10000

// Sends the microphone to the desktop until stopped. VOICE_RECOGNITION is the
// source Android keeps free of noise reduction and automatic gain. UNPROCESSED
// is as raw but about 18 dB quieter, which 16 bits cannot spare.
class MicSender(private val host: String, private val port: Int, private val onFailure: (String) -> Unit) {
    @Volatile private var running = true

    private val worker = thread(name = "mic", start = false) {
        Process.setThreadPriority(Process.THREAD_PRIORITY_URGENT_AUDIO)
        val failure = try {
            send()
        } catch (err: SecurityException) {
            err.message ?: "the microphone permission was refused"
        } catch (err: IOException) {
            err.message ?: "the network refused the microphone"
        }
        if (running && failure != null) onFailure(failure)
    }

    fun start() = worker.start()

    fun stop() {
        running = false
    }

    // Why it ended, or null when it was told to.
    @Throws(SecurityException::class)
    private fun send(): String? {
        val smallest = AudioRecord.getMinBufferSize(MIC_RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
        val recorder = AudioRecord(
            MediaRecorder.AudioSource.VOICE_RECOGNITION, MIC_RATE,
            AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, maxOf(smallest, BUFFER_BYTES),
        )
        try {
            if (recorder.state != AudioRecord.STATE_INITIALIZED) return "the microphone is not available"
            recorder.startRecording()
            DatagramSocket().use { socket -> pump(recorder, socket) }
        } finally {
            recorder.release()
        }
        return if (running) "the microphone stopped" else null
    }

    private fun pump(recorder: AudioRecord, socket: DatagramSocket) {
        val to = InetAddress.getByName(host)
        val rtp = Rtp(Random.nextInt(), Random.nextInt(MAX_SEQUENCE), Random.nextInt())
        val pcm = ByteArray(MIC_FRAME_BYTES)
        while (running && recorder.fill(pcm)) {
            // With the network away a packet is lost, not the recording.
            for (packet in rtp.next(pcm)) runCatching { socket.send(DatagramPacket(packet, packet.size, to, port)) }
        }
    }
}

private fun AudioRecord.fill(into: ByteArray): Boolean {
    var filled = 0
    while (filled < into.size) {
        val read = read(into, filled, into.size - filled)
        if (read <= 0) return false
        filled += read
    }
    return true
}
