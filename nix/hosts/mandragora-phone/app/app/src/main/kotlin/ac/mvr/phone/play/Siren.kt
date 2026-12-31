package ac.mvr.phone.play

import ac.mvr.phone.R
import ac.mvr.phone.logic.sirenSounds
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.media.AudioAttributes
import android.media.AudioManager
import android.media.MediaPlayer
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.PowerManager
import android.os.VibrationAttributes
import android.os.VibrationEffect
import android.os.Vibrator
import android.os.VibratorManager
import android.util.Log
import androidx.core.content.ContextCompat

private const val AFTER_SCREEN_OFF_MS = 700L
private val SHAKE = longArrayOf(0, 1_200, 250, 1_200, 250, 400, 150, 400, 150)
private val ALARM_AUDIO: AudioAttributes = AudioAttributes.Builder()
    .setUsage(AudioAttributes.USAGE_ALARM)
    .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION)
    .build()

// Alarm usage throughout: Android lets it sound on silent and shake with the screen off.
class Siren(context: Context) {
    private val app = context.applicationContext
    private val audio = app.getSystemService(AudioManager::class.java)
    private val vibrator: Vibrator =
        if (Build.VERSION.SDK_INT >= 31) {
            app.getSystemService(VibratorManager::class.java).defaultVibrator
        } else {
            @Suppress("DEPRECATION")
            app.getSystemService(Vibrator::class.java)
        }
    private var player: MediaPlayer? = null
    private var volumeBefore: Int? = null
    private var on = false

    private val main = Handler(Looper.getMainLooper())

    // The power button makes Android cancel every app's vibration, alarms included, a moment after this arrives.
    private val phoneChanged = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) {
            if (intent.action == Intent.ACTION_SCREEN_OFF) main.postDelayed({ keep() }, AFTER_SCREEN_OFF_MS) else if (on) sound()
        }
    }

    fun start() {
        if (!on) {
            on = true
            val changes = IntentFilter(AudioManager.RINGER_MODE_CHANGED_ACTION).apply { addAction(Intent.ACTION_SCREEN_OFF) }
            ContextCompat.registerReceiver(app, phoneChanged, changes, ContextCompat.RECEIVER_NOT_EXPORTED)
        }
        keep()
    }

    /** Safe to repeat: starts again whatever the system cut off. */
    fun keep() {
        if (!on) return
        shake()
        sound()
    }

    fun stop() {
        if (!on) return
        on = false
        app.unregisterReceiver(phoneChanged)
        vibrator.cancel()
        hush()
    }

    private fun shake() {
        val effect = VibrationEffect.createWaveform(SHAKE, 0)
        if (Build.VERSION.SDK_INT >= 33) {
            vibrator.vibrate(effect, VibrationAttributes.createForUsage(VibrationAttributes.USAGE_ALARM))
        } else {
            @Suppress("DEPRECATION")
            vibrator.vibrate(effect, ALARM_AUDIO)
        }
    }

    private fun sound() {
        if (!sirenSounds(audio.ringerMode)) {
            hush()
            return
        }
        if (runCatching { player?.isPlaying }.getOrNull() == true) return
        hush()
        // Do Not Disturb may refuse the volume; the siren then plays at the alarm volume as it is.
        runCatching {
            val before = audio.getStreamVolume(AudioManager.STREAM_ALARM)
            audio.setStreamVolume(AudioManager.STREAM_ALARM, audio.getStreamMaxVolume(AudioManager.STREAM_ALARM), 0)
            volumeBefore = before
        }
        runCatching {
            player = MediaPlayer.create(app, R.raw.siren, ALARM_AUDIO, audio.generateAudioSessionId())?.apply {
                setWakeMode(app, PowerManager.PARTIAL_WAKE_LOCK)
                isLooping = true
                start()
            }
        }.onFailure { Log.e("siren", "the siren did not start", it) }
    }

    private fun hush() {
        player?.let { current ->
            runCatching { current.stop() }
            current.release()
        }
        player = null
        volumeBefore?.let { before -> runCatching { audio.setStreamVolume(AudioManager.STREAM_ALARM, before, 0) } }
        volumeBefore = null
    }
}
