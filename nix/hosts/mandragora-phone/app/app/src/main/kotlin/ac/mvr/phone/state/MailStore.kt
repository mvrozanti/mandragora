package ac.mvr.phone.state

import ac.mvr.phone.inbox.Alerts
import ac.mvr.phone.logic.freshMail
import ac.mvr.phone.net.MailMessageDetail
import ac.mvr.phone.net.MailState
import ac.mvr.phone.net.Unreachable
import ac.mvr.phone.net.json
import ac.mvr.phone.net.parseMail
import ac.mvr.phone.widget.MailWidget
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch
import kotlinx.serialization.encodeToString
import java.io.IOException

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

    private var syncing = false

    /** Reads what the desktop already holds; a failure leaves the last answer standing. */
    suspend fun load(): Boolean {
        val text = attempt { store.bridge.mail(store.prefs.mailFolder.value) }.getOrNull()
        val next = text?.let { attempt { parseMail(it) }.getOrNull() }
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
            val started = attempt { store.bridge.mailRefresh() }.getOrNull()?.started == true
            if (started) {
                var landed = false
                repeat(12) {
                    if (!landed) {
                        kotlinx.coroutines.delay(5_000)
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
            attempt { store.bridge.mailMessage(id) }.onSuccess { detailFlow.value = it }.onFailure { openErrorFlow.value = why(it) }
        }
    }

    fun send(to: String, subject: String, text: String, answers: String?, onSent: () -> Unit) {
        if (sendingFlow.value) return
        sendingFlow.value = true
        sendErrorFlow.value = null
        store.scope.launch {
            val result = attempt { store.bridge.mailSend(to, subject, text, answers) }
            sendingFlow.value = false
            result.onSuccess { onSent() }.onFailure { sendErrorFlow.value = why(it) }
        }
    }

    fun forgetSendError() { sendErrorFlow.value = null }

    private fun why(err: Throwable): String = if (err is Unreachable) "desktop unreachable" else store.code.humanize(err).message ?: "the desktop did not answer"

    private suspend fun <T> attempt(block: suspend () -> T): Result<T> = try {
        Result.success(block())
    } catch (err: CancellationException) {
        throw err
    } catch (err: IOException) {
        Result.failure(err)
    } catch (err: IllegalArgumentException) {
        Result.failure(err)
    }
}
