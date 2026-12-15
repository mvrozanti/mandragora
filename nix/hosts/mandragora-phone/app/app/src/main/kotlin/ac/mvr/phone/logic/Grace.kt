package ac.mvr.phone.logic

import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch

const val GRACE_MS = 5_000L

// A destructive tap that waits before it acts. The wait is held on the phone,
// so an undo sends nothing; once the wait is over the undo no longer applies.
class Grace(private val scope: CoroutineScope, private val ms: Long = GRACE_MS) {
    private val jobs = HashMap<String, Job>()
    private val committed = HashSet<String>()

    private val untilFlow = MutableStateFlow<Map<String, Long>>(emptyMap())
    val until: StateFlow<Map<String, Long>> = untilFlow

    fun start(key: String, commit: suspend () -> Unit) {
        if (key in jobs) return
        untilFlow.value = untilFlow.value + (key to System.currentTimeMillis() + ms)
        val job = scope.launch(start = CoroutineStart.LAZY) {
            delay(ms)
            committed += key
            try {
                commit()
            } finally {
                committed -= key
                jobs.remove(key)
                untilFlow.value = untilFlow.value - key
            }
        }
        jobs[key] = job
        job.start()
    }

    fun undo(key: String) {
        if (key in committed) return
        jobs.remove(key)?.cancel()
        untilFlow.value = untilFlow.value - key
    }
}
