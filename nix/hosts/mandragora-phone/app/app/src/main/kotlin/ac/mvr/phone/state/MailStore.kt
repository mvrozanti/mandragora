package ac.mvr.phone.state

import ac.mvr.phone.inbox.Alerts
import ac.mvr.phone.logic.freshMail
import ac.mvr.phone.net.MAIL_TRASH
import ac.mvr.phone.net.MailMessageDetail
import ac.mvr.phone.net.MailState
import ac.mvr.phone.net.Unreachable
import ac.mvr.phone.net.json
import ac.mvr.phone.net.parseMail
import ac.mvr.phone.widget.MailWidget
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch
import kotlinx.serialization.encodeToString
import java.io.IOException

// A swipe arms the move; it runs five seconds later unless undone, and several can be armed at once.
private const val TRASH_GRACE_MS = 5_000L

class MailStore(private val store: Store) {
    private val stateFlow = MutableStateFlow(store.prefs.lastMail?.let { runCatching { parseMail(it) }.getOrNull() })
    val state: StateFlow<MailState?> = stateFlow

    private val detailFlow = MutableStateFlow<MailMessageDetail?>(null)
    val detail: StateFlow<MailMessageDetail?> = detailFlow

    private val openErrorFlow = MutableStateFlow<String?>(null)
    val openError: StateFlow<String?> = openErrorFlow

    private val sendingFlow = MutableStateFlow(false)
    val sending: StateFlow<Boolean> = sendingFlow

    private val sendErrorFlow = MutableStateFlow<String?>(null)
    val sendError: StateFlow<String?> = sendErrorFlow

    /** The message a tap on the widget asked for, taken once by the screen. */
    val pendingOpen = MutableStateFlow<String?>(null)

    /** Messages a swipe armed for the trash: id to deadline; each moves on its own unless undone. */
    val trashing = MutableStateFlow<Map<String, Long>>(emptyMap())

    val files = MailFiles(store)

    private var syncing = false

    /** Reads what the desktop already holds; a failure leaves the last answer standing. */
    suspend fun load(): Boolean {
        val text = attemptMail { store.bridge.mail(store.prefs.mailFolder.value) }.getOrNull()
        val next = text?.let { attemptMail { parseMail(it) }.getOrNull() }
        if (next != null) {
            stateFlow.value = next
            store.prefs.lastMail = text
            // The palette is only read while the app is open; until then the widget keeps the colours it last wore.
            if (store.palette.value.live) store.prefs.lastMailPalette = json.encodeToString(store.palette.value)
            MailWidget.update(store.appContext)
        }
        return next != null
    }

    fun refresh() = store.scope.launch { load() }

    /** The widget's refresh button: starts the fetch, then shows each look until a fresher one lands. */
    suspend fun sync() {
        if (syncing) return
        syncing = true
        MailWidget.update(store.appContext, "checking hotmail…")
        try {
            val before = stateFlow.value?.syncedAt
            val started = attemptMail { store.bridge.mailRefresh() }.getOrNull()?.started == true
            if (started) {
                var landed = false
                repeat(12) {
                    if (!landed) {
                        delay(5_000)
                        val at = if (load()) stateFlow.value?.syncedAt else null
                        if (at != null && (before == null || at > before)) landed = true
                    }
                }
                MailWidget.update(store.appContext, if (landed) null else "still checking hotmail")
            } else {
                MailWidget.update(store.appContext, "desktop unreachable")
            }
        } finally {
            syncing = false
        }
    }

    /** The inbox long poll saw the bridge's mail change number move, or is seeing it for the first time. */
    fun onSignal() = store.scope.launch {
        val before = stateFlow.value
        if (!load()) return@launch
        val fresh = stateFlow.value?.let { freshMail(before, it) }.orEmpty()
        if (fresh.isNotEmpty() && store.prefs.mailNotify.value) Alerts.postMail(store.appContext, fresh)
    }

    fun show(folder: String) {
        store.prefs.setMailFolder(folder)
        refresh()
    }

    fun open(id: String) {
        detailFlow.value = null
        openErrorFlow.value = null
        store.scope.launch {
            attemptMail { store.bridge.mailMessage(id) }
                .onSuccess { detailFlow.value = it; markRead(id) }
                .onFailure { openErrorFlow.value = mailWhy(store, it) }
        }
    }

    /** The body is on screen, so the message is read: flip the list at once and tell the desktop in the background. */
    private fun markRead(id: String) {
        val state = stateFlow.value
        if (state != null) {
            val message = state.messages.firstOrNull { it.id == id }
            if (message != null && message.unread) {
                val updated = state.messages.map { if (it.id == id) it.copy(unread = false) else it }
                val folders = state.folders.map { if (it.name == state.folder && it.unread > 0) it.copy(unread = it.unread - 1) else it }
                stateFlow.value = state.copy(messages = updated, folders = folders, unread = (state.unread - 1).coerceAtLeast(0))
            }
        }
        store.scope.launch { attemptMail { store.bridge.mailRead(id) } }
    }

    fun send(to: String, subject: String, text: String, answers: String?, onSent: () -> Unit) {
        if (sendingFlow.value) return
        sendingFlow.value = true
        sendErrorFlow.value = null
        store.scope.launch {
            val result = attemptMail { store.bridge.mailSend(to, subject, text, answers) }
            sendingFlow.value = false
            result.onSuccess { onSent() }.onFailure { sendErrorFlow.value = mailWhy(store, it) }
        }
    }

    fun trash(id: String) {
        val until = System.currentTimeMillis() + TRASH_GRACE_MS
        trashing.value = trashing.value + (id to until)
        store.scope.launch {
            delay(TRASH_GRACE_MS + 120)
            if (trashing.value[id] == until) {
                trashing.value = trashing.value - id
                move(id, MAIL_TRASH)
            }
        }
    }

    fun undoTrash(id: String) { trashing.value = trashing.value - id }

    fun move(id: String, to: String) = store.scope.launch {
        attemptMail { store.bridge.mailMove(id, store.prefs.mailFolder.value, to) }
        load()
    }
}

private suspend fun <T> attemptMail(block: suspend () -> T): Result<T> = try {
    Result.success(block())
} catch (err: CancellationException) {
    throw err
} catch (err: IOException) {
    Result.failure(err)
} catch (err: IllegalArgumentException) {
    Result.failure(err)
}

private fun mailWhy(store: Store, err: Throwable): String =
    if (err is Unreachable) "desktop unreachable" else store.code.humanize(err).message ?: "the desktop did not answer"
