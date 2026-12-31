package ac.mvr.phone.state

import ac.mvr.phone.logic.Grace
import ac.mvr.phone.logic.Watch
import ac.mvr.phone.logic.plural
import ac.mvr.phone.logic.watchEvent
import ac.mvr.phone.logic.watcherId
import ac.mvr.phone.logic.watches
import ac.mvr.phone.net.WatchClient
import ac.mvr.phone.net.WatchHealth
import ac.mvr.phone.net.WatchTrigger
import ac.mvr.phone.net.Watcher
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import java.io.IOException
import java.time.Instant

private const val OPEN_LIMIT = 200
private const val HISTORY = 30

class WatchStore(private val store: Store) {
    private val client = WatchClient { store.bridgeUrl + "/api/watch" }

    private val watchersFlow = MutableStateFlow<List<Watcher>?>(null)
    val watchers: StateFlow<List<Watcher>?> = watchersFlow

    // Every open trigger of a place that pages you, newest first: the "needs you" list and the home card.
    private val openFlow = MutableStateFlow<List<WatchTrigger>>(emptyList())
    val open: StateFlow<List<WatchTrigger>> = openFlow

    private val healthFlow = MutableStateFlow<WatchHealth?>(null)
    val health: StateFlow<WatchHealth?> = healthFlow

    private val freshFlow = MutableStateFlow(false)
    val fresh: StateFlow<Boolean> = freshFlow

    // The watch whose own page is showing, by its key; null shows the list.
    private val pageFlow = MutableStateFlow<String?>(null)
    val page: StateFlow<String?> = pageFlow

    // What each watch fired, newest first, for its page and for a group opened past the first page of open items.
    private val historyFlow = MutableStateFlow<Map<String, List<WatchTrigger>>>(emptyMap())
    val history: StateFlow<Map<String, List<WatchTrigger>>> = historyFlow

    private val moreFlow = MutableStateFlow<Set<String>>(emptySet())
    val more: StateFlow<Set<String>> = moreFlow

    private val foldsFlow = MutableStateFlow<Set<String>>(emptySet())
    val folds: StateFlow<Set<String>> = foldsFlow

    private val grace = Grace(store.scope)
    val deleting: StateFlow<Map<String, Long>> = grace.until

    private val workingFlow = MutableStateFlow<Set<Long>>(emptySet())
    val working: StateFlow<Set<Long>> = workingFlow

    private val composingFlow = MutableStateFlow(false)
    val composing: StateFlow<Boolean> = composingFlow

    private val saidFlow = MutableStateFlow<String?>(null)
    val said: StateFlow<String?> = saidFlow

    // While the watch screen is in front, a new push shows up in its list rather than as a notification.
    val viewing = MutableStateFlow(false)

    suspend fun refresh() {
        runCatching {
            watchersFlow.value = client.watchers()
            openFlow.value = client.open(OPEN_LIMIT)
        }.onFailure { freshFlow.value = false }.getOrThrow()
        freshFlow.value = true
        runCatching { healthFlow.value = client.health() }
        val keep = setOfNotNull(pageFlow.value) + moreFlow.value.filter { it in historyFlow.value }
        keep.forEach { key -> find(key)?.let { loadHistory(it) } }
    }

    fun openTriggerCount(list: List<Watcher>): Int = list.filter { it.live }.sumOf { it.openTriggerCount }

    fun find(key: String): Watch? = watchersFlow.value?.let { list -> watches(list).firstOrNull { it.key == key } }

    fun show(watch: Watch) {
        pageFlow.value = watch.key
        store.act { loadHistory(watch) }
    }

    fun back() {
        pageFlow.value = null
    }

    fun fold(name: String) {
        foldsFlow.value = if (name in foldsFlow.value) foldsFlow.value - name else foldsFlow.value + name
    }

    // "N more" on a group: the open list stops at OPEN_LIMIT, so a group bigger than what came with it loads its own.
    fun more(watch: Watch, loaded: Int) {
        if (watch.key in moreFlow.value) {
            moreFlow.value = moreFlow.value - watch.key
            return
        }
        moreFlow.value = moreFlow.value + watch.key
        if (loaded < watch.needs) store.act { loadHistory(watch) }
    }

    private suspend fun loadHistory(watch: Watch) {
        val lists = watch.places.map { place -> client.triggers(place.id, place.openTriggerCount.coerceIn(HISTORY, OPEN_LIMIT)) }
        val merged = lists.flatten().distinctBy { it.id }.sortedByDescending { it.id }
        historyFlow.value = historyFlow.value + (watch.key to merged)
    }

    fun ack(eventId: Long): Job = store.act {
        readable { client.ack(eventId) }
        store.inbox.accepted { it.watchEvent() == eventId }
        markAcked(eventId)
        refresh()
    }

    fun ackWatch(watch: Watch): Job = busy(watch.ids) {
        val places = watch.places.filter { it.openTriggerCount > 0 }.ifEmpty { watch.places }
        places.forEach { readable { client.ackAll(it.id) } }
        store.inbox.accepted { it.watcherId() in watch.ids }
        refresh()
    }

    // One switch for the whole watch: a watch half paused resumes, as the button says.
    fun toggleWatch(watch: Watch): Job = busy(watch.ids) {
        val target = !watch.enabled
        watch.places.filter { it.enabled != target }.forEach { readable { client.toggle(it.id) } }
        refresh()
    }

    fun testAlarm(watch: Watch): Job = busy(watch.ids) {
        readable { client.testAlarm() }
        saidFlow.value = "test alarm sent · accept it here or on the desktop"
        refresh()
    }

    // Once or repeat belongs to the whole watch: the server applies it to every place.
    fun setOnce(watch: Watch, once: Boolean): Job = busy(watch.ids) {
        readable { client.stopAfter(watch.places.first().id, if (once) 1 else 0) }
        refresh()
    }

    fun toggle(watcher: Long): Job = busy(setOf(watcher)) {
        readable { client.toggle(watcher) }
        refresh()
    }

    fun pollWatch(watch: Watch): Job = busy(watch.ids) {
        var inserted = 0
        var fetched = 0
        watch.places.forEach { place ->
            val polled = readable { client.poll(place.id) }
            inserted += polled.inserted
            fetched += polled.fetched
        }
        saidFlow.value = polledLine(inserted, fetched)
        refresh()
    }

    fun poll(watcher: Long): Job = busy(setOf(watcher)) {
        val polled = readable { client.poll(watcher) }
        saidFlow.value = polledLine(polled.inserted, polled.fetched)
        refresh()
    }

    private fun polledLine(inserted: Int, fetched: Int): String =
        if (inserted > 0) "$inserted new of $fetched fetched" else "nothing new · $fetched fetched"

    fun delete(watch: Watch) = grace.start(watch.key) {
        store.act { drop(watch) }.join()
    }

    fun undoDelete(watch: Watch) = grace.undo(watch.key)

    private suspend fun drop(watch: Watch) {
        val first = watch.places.first()
        val group = first.watchId
        val dropped = readable { if (group != null) client.dropWatch(group) else client.dropWatcher(first.id) }
        store.inbox.accepted { it.watcherId() in watch.ids }
        watchersFlow.value = watchersFlow.value?.filterNot { it.dropKey == watch.key }
        if (pageFlow.value == watch.key) pageFlow.value = null
        historyFlow.value = historyFlow.value - watch.key
        moreFlow.value = moreFlow.value - watch.key
        saidFlow.value = if (group != null) "stopped watching ${dropped.condition ?: watch.title} · ${plural(dropped.places, "place")}" else "removed ${watch.title}"
        refresh()
    }

    // onBuilt runs only when the watch exists, so a failed sentence stays in the box.
    fun compose(text: String, once: Boolean, onBuilt: () -> Unit): Job {
        val sentence = text.trim()
        return store.act {
            if (sentence.isEmpty() || composingFlow.value) return@act
            composingFlow.value = true
            try {
                val created = readable { client.compose(sentence, if (once) 1 else 0) }
                saidFlow.value = "watching, ${if (once) "once" else "repeat"}: $sentence · ${plural(created.created.size, "place")}"
                onBuilt()
                refresh()
            } finally {
                composingFlow.value = false
            }
        }
    }

    fun dismissSaid() {
        saidFlow.value = null
    }

    private fun markAcked(eventId: Long) {
        val stamp = Instant.now().toString()
        historyFlow.value = historyFlow.value.mapValues { (_, list) -> list.map { if (it.id == eventId) it.copy(ackedAt = stamp) else it } }
        openFlow.value = openFlow.value.filterNot { it.id == eventId }
    }

    private fun busy(ids: Set<Long>, block: suspend () -> Unit): Job = store.act {
        workingFlow.value = workingFlow.value + ids
        try {
            block()
        } finally {
            workingFlow.value = workingFlow.value - ids
        }
    }

    private suspend fun <T> readable(call: suspend () -> T): T = try {
        call()
    } catch (err: IOException) {
        val text = err.message ?: ""
        val reason = Regex("\"(?:detail|error)\":\\s*\"([^\"]+)\"").find(text)?.groupValues?.get(1)
        if (reason != null) throw IllegalStateException(reason, err) else throw err
    }
}
