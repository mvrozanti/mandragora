package ac.mvr.phone.state

import ac.mvr.phone.logic.DictationPhase
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch
import java.io.File
import java.io.IOException

// What was said to the code screen, from the recording to the words. Nothing
// here may hold the box: he can type, drop it or change session while the
// desktop writes it down. A recording leaves the phone only once its words
// have arrived or he drops it; when the desktop fails it is kept to try again.
class Dictation(
    private val scope: CoroutineScope,
    private val kept: File,
    private val transcribe: suspend (File) -> String,
    private val deliver: (into: String, text: String) -> Unit,
    private val report: (Throwable) -> Unit,
) {
    private val phaseFlow = MutableStateFlow(if (kept.length() > 0) DictationPhase.KEPT else DictationPhase.IDLE)
    val phase: StateFlow<DictationPhase> = phaseFlow

    private var job: Job? = null

    // [audio] was said to the session whose box is [into].
    fun hear(audio: File, into: String) {
        keep(audio)
        send(into)
    }

    // Takes [audio] in without sending it: the desktop could not write it down.
    fun keep(audio: File) {
        job?.cancel()
        kept.delete()
        val moved = audio.renameTo(kept)
        phaseFlow.value = if (moved) DictationPhase.KEPT else DictationPhase.IDLE
        if (!moved) report(IllegalStateException("the recording could not be kept"))
    }

    // Sends the kept recording's words to the session whose box is [into].
    fun send(into: String) {
        if (phaseFlow.value != DictationPhase.KEPT) return
        phaseFlow.value = DictationPhase.HEARING
        job = scope.launch {
            try {
                val text = transcribe(kept)
                done()
                if (text.isBlank()) report(IllegalStateException("heard nothing")) else deliver(into, text)
            } catch (err: CancellationException) {
                throw err
            } catch (err: IOException) {
                phaseFlow.value = DictationPhase.KEPT
                report(err)
            } catch (err: IllegalArgumentException) {
                phaseFlow.value = DictationPhase.KEPT
                report(err)
            }
        }
    }

    fun drop() {
        job?.cancel()
        done()
    }

    private fun done() {
        kept.delete()
        phaseFlow.value = DictationPhase.IDLE
    }
}
