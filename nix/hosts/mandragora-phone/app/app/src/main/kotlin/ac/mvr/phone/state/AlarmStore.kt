package ac.mvr.phone.state

import ac.mvr.phone.inbox.Alerts
import ac.mvr.phone.logic.ALARM_WAIT_S
import ac.mvr.phone.logic.AlarmMove
import ac.mvr.phone.logic.alarmFollows
import ac.mvr.phone.logic.alarmMove
import ac.mvr.phone.logic.alarmPauseMs
import ac.mvr.phone.logic.watchEvent
import ac.mvr.phone.net.Alarm
import ac.mvr.phone.net.AlarmClient
import ac.mvr.phone.net.AlarmState
import ac.mvr.phone.net.InboxItem
import ac.mvr.phone.play.Siren
import android.util.Log
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.filter
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.merge
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.withTimeoutOrNull

// Three rounds of the shake pattern, so starting it again is not felt as a gap.
private const val KEEP_MS = 12_000L
private const val TELL_TRIES = 60

class AlarmStore(private val store: Store, private val client: AlarmClient = AlarmClient()) {
    private val siren = Siren(store.appContext)
    private val ringing = MutableStateFlow<Alarm?>(null)
    private val poke = MutableSharedFlow<Unit>(extraBufferCapacity = 1)
    private var misses = 0
    private var known: Long? = null

    // The server keeps the one alarm state that the desktop follows too, so accepting on either stops both.
    suspend fun follow() {
        while (currentCoroutineContext().isActive) {
            val direct = alarmFollows(ringing.value != null, store.inbox.live.value)
            val state = ask(if (direct) known else null)
            if (state == null) {
                misses++
                known = null
            } else {
                misses = 0
                known = state.event
                absorb(state)
            }
            val live = store.inbox.live.value
            withTimeoutOrNull(alarmPauseMs(ringing.value != null, live, misses)) {
                merge(poke, store.inbox.live.filter { it != live }).first()
            }
        }
    }

    /** Shakes and sounds for as long as the alarm stands, and puts back what the system or a swipe took away. */
    suspend fun sound() {
        ringing.collectLatest { alarm ->
            if (alarm == null) {
                siren.stop()
                Alerts.quiet(store.appContext)
                return@collectLatest
            }
            siren.start()
            while (true) {
                Alerts.siren(store.appContext, alarm)
                siren.keep()
                delay(KEEP_MS)
            }
        }
    }

    // A push can be hours old, delivered when the phone came back: it rings unless the server says it is over.
    fun pushed(item: InboxItem) {
        val event = item.watchEvent() ?: return
        store.scope.launch {
            val state = ask(null)
            if (state != null) absorb(state) else if (event > store.prefs.alarmAccepted) ring(Alarm(event, item.title, item.text, item.link))
        }
    }

    suspend fun accept(event: Long) {
        store.prefs.alarmAccepted = maxOf(event, store.prefs.alarmAccepted)
        if ((ringing.value?.event ?: 0L) <= event) ringing.value = null
        poke.tryEmit(Unit)
        if (!tell(event)) store.scope.launch { keepTelling(event) }
    }

    // Not left to follow(): its open request can hang for a minute on a dead connection while the desktop still sounds.
    // Apart from accept(), which a broadcast waits for and Android allows only seconds.
    private suspend fun keepTelling(event: Long) {
        for (miss in 1..TELL_TRIES) {
            delay(alarmPauseMs(ringing = true, deskLive = false, misses = miss))
            if (tell(event)) return
        }
    }

    private fun ring(alarm: Alarm) {
        Log.w("siren", "alarm ${alarm.event}: ${alarm.title}")
        ringing.value = alarm
        poke.tryEmit(Unit)
    }

    private suspend fun absorb(state: AlarmState) {
        when (alarmMove(state.event, ringing.value?.event ?: 0L, store.prefs.alarmAccepted)) {
            AlarmMove.RING -> ring(state.alarm ?: Alarm(state.event, "nuclear alarm"))
            AlarmMove.STOP -> ringing.value = null
            // Accepted here, and the server never heard of it: the app died or gave up trying.
            AlarmMove.TELL -> tell(state.event)
            AlarmMove.REST -> Unit
        }
    }

    private suspend fun tell(event: Long): Boolean = attempt { client.accept(event) } != null

    private suspend fun ask(seen: Long?): AlarmState? = attempt { client.state(seen, if (seen == null) 0 else ALARM_WAIT_S) }

    private suspend fun <T> attempt(call: suspend () -> T): T? = try {
        call()
    } catch (err: CancellationException) {
        throw err
    } catch (err: java.io.IOException) {
        Log.i("siren", "watch did not answer: ${err.message}")
        null
    } catch (err: IllegalArgumentException) {
        Log.w("siren", "watch answered something else", err)
        null
    }
}
