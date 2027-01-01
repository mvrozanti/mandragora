package ac.mvr.phone.play

import ac.mvr.phone.MainActivity
import ac.mvr.phone.R
import ac.mvr.phone.logic.micLine
import ac.mvr.phone.net.MicState
import ac.mvr.phone.store
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.net.wifi.WifiManager
import android.os.Build
import android.os.IBinder
import android.os.PowerManager
import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

private const val NOTICE_ID = 7005
private const val CHANNEL = "mic"
private const val ACTION_END = "ac.mvr.phone.play.END_MIC"
private const val AWAKE_MS = 10 * 60_000L

// Holds the microphone while the desktop uses it, with the screen off and
// behind other apps; see TalkService for why that takes a service. It lives as
// long as the store says the microphone is on.
class MicService : Service() {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private var awake: PowerManager.WakeLock? = null
    private var wifi: WifiManager.WifiLock? = null
    private var sender: MicSender? = null

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        val manager = getSystemService(NotificationManager::class.java)
        manager.createNotificationChannel(
            NotificationChannel(CHANNEL, "microphone", NotificationManager.IMPORTANCE_LOW).apply {
                description = "this phone is the desktop's microphone"
                setShowBadge(false)
            },
        )
        val mic = store.mic
        val type = if (Build.VERSION.SDK_INT >= 30) ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE else 0
        val held = runCatching { ServiceCompat.startForeground(this, NOTICE_ID, notice(mic.state.value ?: MicState()), type) }
        if (held.isFailure) {
            mic.fail("Android did not let the app keep the microphone")
            stopSelf()
            return
        }
        stayAwake()
        sender = MicSender(store.desktopIp, mic.port) { why -> scope.launch { mic.fail(why) } }.also { it.start() }
        scope.launch {
            mic.state.collect { state ->
                if (state == null) stopSelf() else manager.notify(NOTICE_ID, notice(state))
            }
        }
    }

    // On a clock of its own: the state above says nothing while nothing
    // changes, which is most of a long recording.
    private fun stayAwake() {
        awake = getSystemService(PowerManager::class.java)
            .newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "mandragora:mic")
            .apply { setReferenceCounted(false) }
        scope.launch {
            while (true) {
                awake?.acquire(AWAKE_MS)
                delay(AWAKE_MS / 2)
            }
        }
        // Without it the wifi naps between packets once the screen is off.
        // The low-latency mode that replaces it only works with the screen on.
        @Suppress("DEPRECATION")
        wifi = applicationContext.getSystemService(WifiManager::class.java)
            .createWifiLock(WifiManager.WIFI_MODE_FULL_HIGH_PERF, "mandragora:mic")
            .apply { setReferenceCounted(false); acquire() }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == ACTION_END) store.mic.stop()
        return START_NOT_STICKY
    }

    // Swiping the app away is him closing it.
    override fun onTaskRemoved(rootIntent: Intent?) = store.mic.stop()

    override fun onDestroy() {
        sender?.stop()
        scope.cancel()
        wifi?.release()
        awake?.release()
        super.onDestroy()
    }

    private fun notice(state: MicState): Notification {
        val open = Intent(this, MainActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP)
        val end = Intent(this, MicService::class.java).setAction(ACTION_END)
        val flags = PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT
        return NotificationCompat.Builder(this, CHANNEL)
            .setSmallIcon(R.drawable.ic_launcher_mono)
            .setContentTitle("microphone")
            .setContentText(micLine(state.receiving, state.listeners))
            .setOngoing(true)
            .setShowWhen(false)
            .setOnlyAlertOnce(true)
            // Ungrouped, Android folds it in with the inbox listener and hides "turn off".
            .setGroup(CHANNEL)
            .setForegroundServiceBehavior(NotificationCompat.FOREGROUND_SERVICE_IMMEDIATE)
            .setContentIntent(PendingIntent.getActivity(this, NOTICE_ID, open, flags))
            .addAction(0, "turn off", PendingIntent.getService(this, NOTICE_ID, end, flags))
            .build()
    }

    companion object {
        // Called with the app in front, the only time Android lets a service
        // take the microphone along.
        fun start(context: Context): Boolean = runCatching { context.startService(Intent(context, MicService::class.java)) }.isSuccess
    }
}
