package ac.mvr.phone.state

import ac.mvr.phone.logic.Contact
import ac.mvr.phone.net.MicState
import ac.mvr.phone.net.Ports
import ac.mvr.phone.play.MicService
import android.os.SystemClock
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch
import java.io.IOException

private const val ASK_EVERY_MS = 5_000L
private const val LOST_MS = 2 * 60_000L

// The phone as the desktop's microphone. On means both halves are: MicService
// sends the sound, and the desktop has a device that plays it to whatever
// records. The desktop ends it when nothing has used it for a while, so its
// word is asked for the whole time.
class MicStore(private val store: Store) {
    private val stateFlow = MutableStateFlow<MicState?>(null)

    // What the desktop last said; null while the microphone is off.
    val state: StateFlow<MicState?> = stateFlow
    val port: Int get() = (store.config.value?.ports ?: Ports()).mic
    private var job: Job? = null
    private var ending: Job? = null

    fun toggle() = if (stateFlow.value == null) start() else stop()

    fun start() {
        if (stateFlow.value != null) return
        stateFlow.value = MicState(on = true)
        if (!MicService.start(store.appContext)) return fail("Android did not let the app keep the microphone")
        val before = ending
        job = store.scope.launch {
            // An "off" still on its way would undo this "on".
            before?.join()
            try {
                stateFlow.value = store.bridge.mic(true)
                follow()
                stateFlow.value = null
            } catch (err: CancellationException) {
                throw err
            } catch (err: IOException) {
                stateFlow.value = null
                store.report(err)
            }
        }
    }

    // Off on this phone at once. A desktop that does not hear of it ends by
    // itself when no sound comes.
    fun stop() {
        job?.cancel()
        stateFlow.value = null
        ending = store.scope.launch { runCatching { store.bridge.mic(false) } }
    }

    fun fail(why: String) {
        stop()
        store.report(IllegalStateException(why))
    }

    // Returns when the desktop has switched it off.
    private suspend fun follow() {
        val contact = Contact(LOST_MS, SystemClock.elapsedRealtime())
        while (true) {
            delay(ASK_EVERY_MS)
            val said = try {
                store.bridge.micState()
            } catch (_: IOException) {
                null
            }
            if (contact.lost(SystemClock.elapsedRealtime(), said != null)) throw IOException("microphone off: the desktop has been out of reach for two minutes")
            if (said?.on == false) return
            stateFlow.value = said ?: MicState(on = true)
        }
    }
}
