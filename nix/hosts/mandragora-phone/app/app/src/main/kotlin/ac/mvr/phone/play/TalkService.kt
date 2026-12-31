package ac.mvr.phone.play

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder
import android.os.PowerManager
import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import ac.mvr.phone.MainActivity
import ac.mvr.phone.R
import ac.mvr.phone.state.TalkPhase
import ac.mvr.phone.store
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.launch

private const val NOTICE_ID = 7003
private const val CHANNEL = "talk"
private const val ACTION_END = "ac.mvr.phone.play.END_TALK"
private const val AWAKE_MS = 60 * 60_000L

private fun saying(phase: TalkPhase): String = when (phase) {
    TalkPhase.LISTENING -> "listening"
    TalkPhase.HEARING -> "transcribing…"
    TalkPhase.WORKING -> "claude is working…"
    TalkPhase.SPEAKING -> "speaking · talk to cut in"
    TalkPhase.ASKING -> "answer out loud"
}

// Keeps voice mode going while another app is in front or the screen is off.
// Android mutes the microphone of an app that is not on screen unless a
// service like this one was started while it was. It lives exactly as long as
// the conversation, and its notification says what is going on and ends it.
class TalkService : Service() {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private var awake: PowerManager.WakeLock? = null

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        val manager = getSystemService(NotificationManager::class.java)
        manager.createNotificationChannel(
            NotificationChannel(CHANNEL, "voice mode", NotificationManager.IMPORTANCE_LOW).apply {
                description = "a spoken conversation that is going on"
                setShowBadge(false)
            },
        )
        val talk = store.talk
        val type = if (Build.VERSION.SDK_INT >= 30) ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE else 0
        talk.outlivesScreen = runCatching {
            ServiceCompat.startForeground(this, NOTICE_ID, notice(talk.phase.value ?: TalkPhase.LISTENING), type)
        }.isSuccess
        awake = getSystemService(PowerManager::class.java)
            .newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "mandragora:talk")
            .apply { setReferenceCounted(false) }
        scope.launch {
            talk.phase.collect { phase ->
                if (phase == null || !talk.outlivesScreen) {
                    stopSelf()
                } else {
                    // Each step renews it, so only a turn of over an hour can
                    // let the phone sleep with the conversation still open.
                    awake?.acquire(AWAKE_MS)
                    manager.notify(NOTICE_ID, notice(phase))
                }
            }
        }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == ACTION_END) store.talk.end()
        return START_NOT_STICKY
    }

    // Swiping the app away is him closing it.
    override fun onTaskRemoved(rootIntent: Intent?) = store.talk.end()

    override fun onDestroy() {
        store.talk.outlivesScreen = false
        scope.cancel()
        awake?.release()
        super.onDestroy()
    }

    private fun notice(phase: TalkPhase): Notification {
        val open = Intent(this, MainActivity::class.java).putExtra("screen", "code").addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP)
        val end = Intent(this, TalkService::class.java).setAction(ACTION_END)
        val flags = PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT
        return NotificationCompat.Builder(this, CHANNEL)
            .setSmallIcon(R.drawable.ic_launcher_mono)
            .setContentTitle("voice mode")
            .setContentText(saying(phase))
            .setOngoing(true)
            .setShowWhen(false)
            .setOnlyAlertOnce(true)
            // Ungrouped, Android folds it in with the inbox listener and hides "end".
            .setGroup(CHANNEL)
            .setForegroundServiceBehavior(NotificationCompat.FOREGROUND_SERVICE_IMMEDIATE)
            .setContentIntent(PendingIntent.getActivity(this, NOTICE_ID, open, flags))
            .addAction(0, "end", PendingIntent.getService(this, NOTICE_ID, end, flags))
            .build()
    }

    companion object {
        // Called with the app in front, the only time Android lets a service
        // take the microphone along.
        fun start(context: Context) {
            runCatching { context.startService(Intent(context, TalkService::class.java)) }
        }
    }
}
