package ac.mvr.phone.state

import ac.mvr.phone.net.MetricsFeed
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import java.io.IOException

class MetricsStore(private val store: Store) {
    private val stateFlow = MutableStateFlow<MetricsFeed?>(null)
    val state: StateFlow<MetricsFeed?> = stateFlow

    private val freshFlow = MutableStateFlow(false)
    val fresh: StateFlow<Boolean> = freshFlow

    private val rangeFlow = MutableStateFlow("6h")
    val range: StateFlow<String> = rangeFlow

    suspend fun refresh() {
        try {
            val asked = rangeFlow.value
            val feed = store.bridge.metrics(asked)
            if (rangeFlow.value != asked) return
            stateFlow.value = feed
            freshFlow.value = true
        } catch (err: IOException) {
            freshFlow.value = false
            throw err
        }
    }

    fun setRange(value: String) {
        if (value == rangeFlow.value) return
        rangeFlow.value = value
        store.act { refresh() }
    }
}
