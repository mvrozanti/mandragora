package ac.mvr.phone.play

import android.content.Context
import android.media.MediaRecorder
import android.os.Build
import java.io.File

class Voice(private val context: Context, private val name: String = "voice.m4a") {
    private var recorder: MediaRecorder? = null
    private val file: File get() = File(context.cacheDir, name)

    val recording: Boolean get() = recorder != null

    fun start(): Boolean {
        release()
        file.delete()
        return runCatching {
            val made = if (Build.VERSION.SDK_INT >= 31) MediaRecorder(context) else @Suppress("DEPRECATION") MediaRecorder()
            recorder = made
            made.setAudioSource(MediaRecorder.AudioSource.VOICE_RECOGNITION)
            made.setOutputFormat(MediaRecorder.OutputFormat.MPEG_4)
            made.setAudioEncoder(MediaRecorder.AudioEncoder.AAC)
            made.setAudioSamplingRate(16_000)
            made.setAudioChannels(1)
            made.setAudioEncodingBitRate(32_000)
            made.setOutputFile(file.absolutePath)
            made.prepare()
            made.start()
        }.onFailure { release() }.isSuccess
    }

    // The loudest sample since the last call, 0 to 32767; 0 when not recording.
    fun level(): Int = runCatching { recorder?.maxAmplitude ?: 0 }.getOrDefault(0)

    fun finish(): File? {
        val stopped = runCatching { recorder?.stop() }.isSuccess
        release()
        return file.takeIf { stopped && it.length() > 0 }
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
