package ac.mvr.phone.play

import android.content.Context
import android.media.MediaCodec
import android.media.MediaExtractor
import android.media.MediaFormat
import android.media.MediaMuxer
import android.media.MediaRecorder
import android.os.Build
import android.os.SystemClock
import java.io.File
import java.nio.ByteBuffer

private const val SAMPLE_BYTES = 64 * 1024

// VOICE_COMMUNICATION is the source the phone cancels its own speaker's echo
// on, so it is the one that listens while a reply is spoken.
class Voice(
    private val context: Context,
    private val name: String = "voice.m4a",
    private val source: Int = MediaRecorder.AudioSource.VOICE_RECOGNITION,
) {
    private var recorder: MediaRecorder? = null
    private val file: File get() = File(context.cacheDir, name)

    val recording: Boolean get() = recorder != null

    // When the recording began, on SystemClock.elapsedRealtime().
    var startedAt = -1L
        private set

    fun start(): Boolean {
        release()
        file.delete()
        return runCatching {
            val made = if (Build.VERSION.SDK_INT >= 31) MediaRecorder(context) else @Suppress("DEPRECATION") MediaRecorder()
            recorder = made
            made.setAudioSource(source)
            made.setOutputFormat(MediaRecorder.OutputFormat.MPEG_4)
            made.setAudioEncoder(MediaRecorder.AudioEncoder.AAC)
            made.setAudioSamplingRate(16_000)
            made.setAudioChannels(1)
            made.setAudioEncodingBitRate(32_000)
            made.setOutputFile(file.absolutePath)
            made.prepare()
            made.start()
            startedAt = SystemClock.elapsedRealtime()
        }.onFailure { release() }.isSuccess
    }

    // The loudest sample since the last call, 0 to 32767; 0 when not recording.
    fun level(): Int = runCatching { recorder?.maxAmplitude ?: 0 }.getOrDefault(0)

    // The recording, from [fromMs] into it when that is past its start.
    fun finish(fromMs: Long = 0): File? {
        val stopped = runCatching { recorder?.stop() }.isSuccess
        release()
        val whole = file.takeIf { stopped && it.length() > 0 }
        return if (whole == null || fromMs <= 0) whole else from(whole, fromMs * 1_000)
    }

    // The part from [startUs] on, or the whole recording when it cannot be cut.
    private fun from(whole: File, startUs: Long): File {
        val out = File(context.cacheDir, "from-$name")
        val cut = runCatching { copy(whole, out, startUs) }.getOrDefault(false)
        if (!cut) out.delete()
        return if (cut) out.also { whole.delete() } else whole
    }

    // Copies the AAC frames from [startUs] on into [out], without
    // re-encoding: every AAC frame stands alone.
    private fun copy(whole: File, out: File, startUs: Long): Boolean {
        val muxer = MediaMuxer(out.absolutePath, MediaMuxer.OutputFormat.MUXER_OUTPUT_MPEG_4)
        val extractor = MediaExtractor()
        try {
            extractor.setDataSource(whole.absolutePath)
            val track = (0 until extractor.trackCount).first {
                extractor.getTrackFormat(it).getString(MediaFormat.KEY_MIME)?.startsWith("audio/") == true
            }
            extractor.selectTrack(track)
            val into = muxer.addTrack(extractor.getTrackFormat(track))
            muxer.start()
            extractor.seekTo(startUs, MediaExtractor.SEEK_TO_PREVIOUS_SYNC)
            val wrote = samples(extractor, muxer, into, startUs)
            muxer.stop()
            return wrote > 0 && out.length() > 0
        } finally {
            muxer.release()
            extractor.release()
        }
    }

    private fun samples(extractor: MediaExtractor, muxer: MediaMuxer, into: Int, startUs: Long): Int {
        val buffer = ByteBuffer.allocate(SAMPLE_BYTES)
        val info = MediaCodec.BufferInfo()
        var base = -1L
        var wrote = 0
        var size = extractor.readSampleData(buffer, 0)
        while (size >= 0) {
            val at = extractor.sampleTime
            if (at >= startUs) {
                if (base < 0) base = at
                info.set(0, size, at - base, MediaCodec.BUFFER_FLAG_KEY_FRAME)
                muxer.writeSampleData(into, buffer, info)
                wrote += 1
            }
            extractor.advance()
            size = extractor.readSampleData(buffer, 0)
        }
        return wrote
    }

    fun cancel() {
        runCatching { recorder?.stop() }
        release()
        file.delete()
    }

    private fun release() {
        recorder?.release()
        recorder = null
    }
}
