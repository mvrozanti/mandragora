package ac.mvr.phone.state

import ac.mvr.phone.BuildConfig
import ac.mvr.phone.inbox.Alerts
import ac.mvr.phone.logic.isWatchCopy
import ac.mvr.phone.logic.newBuild
import ac.mvr.phone.net.InboxItem
import ac.mvr.phone.net.InboxView
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch

class InboxStore(private val store: Store) {
    private val itemsFlow = MutableStateFlow<List<InboxItem>>(emptyList())
    val items: StateFlow<List<InboxItem>> = itemsFlow

    private val readFlow = MutableStateFlow(0L)
    val read: StateFlow<Long> = readFlow

    private val liveFlow = MutableStateFlow(false)
    val live: StateFlow<Boolean> = liveFlow

    val viewing = MutableStateFlow(false)

    private val forwardFlow = MutableStateFlow<Boolean?>(null)
    val forward: StateFlow<Boolean?> = forwardFlow

    // Watch pushes stay in the feed only to notify; the watch screen shows and settles them.
    val unread: StateFlow<Int> = combine(itemsFlow, readFlow) { items, read -> items.count { it.id > read && !it.isWatchCopy() } }
        .stateIn(store.scope, SharingStarted.Eagerly, 0)

    private var last = 0L
    private var published: Long? = null
    private var checked = 0L
    private var mailSignal: String? = null

    suspend fun listen() {
        var backoff = MIN_BACKOFF
        var synced = false
        while (currentCoroutineContext().isActive) {
            val view = runCatching {
                store.bridge.inbox(
                    if (synced) last else 0L,
                    if (synced) WAIT_SECONDS else 0,
                    published.takeIf { synced },
                    forwardFlow.value.takeIf { synced },
                    mailSignal.takeIf { synced },
                )
            }.getOrNull()
            when {
                view == null -> {
                    liveFlow.value = false
                    synced = false
                    delay(backoff)
                    backoff = (backoff * 2).coerceAtMost(MAX_BACKOFF)
                }
                synced && view.last < last -> synced = false
                else -> {
                    absorb(view, replace = !synced)
                    synced = true
                    liveFlow.value = true
                    backoff = MIN_BACKOFF
                }
            }
        }
    }

    private fun absorb(view: InboxView, replace: Boolean) {
        published = view.app
        forwardFlow.value = view.forward
        if (view.mail != mailSignal) store.mail.onSignal()
        mailSignal = view.mail
        if (newBuild(view.app, BuildConfig.VERSION_CODE.toLong(), checked)) {
            checked = view.app
            store.scope.launch { runCatching { store.update.refresh() } }
        }
        itemsFlow.value = if (replace) view.items else (itemsFlow.value + view.items).distinctBy { it.id }.takeLast(KEEP)
        readFlow.value = view.read
        last = view.last
        val notified = store.prefs.inboxNotified
        if (notified < 0 || notified > view.last) {
            store.prefs.inboxNotified = view.last
            return
        }
        val fresh = view.items.filter { it.id > notified && it.id > view.read }
        fresh.filter { it.siren }.maxByOrNull { it.id }?.let { store.alarm.pushed(it) }
        fresh.filterNot { it.siren || showing(it) }.forEach { Alerts.post(store.appContext, it) }
        if (view.last > notified) store.prefs.inboxNotified = view.last
        itemsFlow.value.filter { it.id <= view.read && !it.isWatchCopy() }.forEach { Alerts.cancel(store.appContext, it.id) }
    }

    private fun showing(item: InboxItem): Boolean =
        store.foreground.value && if (item.isWatchCopy()) store.watch.viewing.value else viewing.value

    private fun watchCopies(): Set<Long> = itemsFlow.value.filter { it.isWatchCopy() }.mapTo(HashSet()) { it.id }

    /** A trigger accepted on the phone takes its notification with it. */
    fun accepted(match: (InboxItem) -> Boolean) {
        itemsFlow.value.filter { it.isWatchCopy() && match(it) }.forEach { Alerts.cancel(store.appContext, it.id) }
    }

    fun setForward(on: Boolean) {
        val before = forwardFlow.value
        forwardFlow.value = on
        store.act {
            val result = runCatching { store.bridge.setForward(on) }
            forwardFlow.value = result.getOrNull()?.on ?: before
            result.getOrThrow()
        }
    }

    fun markRead() {
        val upTo = itemsFlow.value.maxOfOrNull { it.id } ?: return
        Alerts.clear(store.appContext, keep = watchCopies())
        if (upTo <= readFlow.value) return
        readFlow.value = upTo
        store.act { store.bridge.inboxRead(upTo) }
    }

    fun dismiss(ids: List<Long>) {
        itemsFlow.value = itemsFlow.value.filterNot { it.id in ids }
        ids.forEach { Alerts.cancel(store.appContext, it) }
        store.act { ids.forEach { store.bridge.inboxDrop(id = it) } }
    }

    fun clear() {
        val upTo = itemsFlow.value.maxOfOrNull { it.id } ?: return
        val keep = watchCopies()
        itemsFlow.value = itemsFlow.value.filter { it.id in keep }
        Alerts.clear(store.appContext, keep = keep)
        store.act { store.bridge.inboxDrop(upTo = upTo) }
    }

    private companion object {
        const val WAIT_SECONDS = 45
        const val KEEP = 300
        const val MIN_BACKOFF = 2_000L
        const val MAX_BACKOFF = 60_000L
    }
}
