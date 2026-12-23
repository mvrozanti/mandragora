package ac.mvr.phone.state

import ac.mvr.phone.inbox.Alerts
import ac.mvr.phone.logic.countUnread
import ac.mvr.phone.logic.visibleMessages
import ac.mvr.phone.net.MailMessageDetail
import ac.mvr.phone.net.MailState
import ac.mvr.phone.net.json
import ac.mvr.phone.net.parseMail
import ac.mvr.phone.widget.MailWidget
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.serialization.encodeToString

class MailStore(private val store: Store) {
    private val stateFlow = MutableStateFlow<MailState?>(store.prefs.lastMail?.let { runCatching { parseMail(it) }.getOrNull() })
    val state: StateFlow<MailState?> = stateFlow

    private val detailFlow = MutableStateFlow<MailMessageDetail?>(null)
    val detail: StateFlow<MailMessageDetail?> = detailFlow

    private val sendingFlow = MutableStateFlow(false)
    val sending: StateFlow<Boolean> = sendingFlow

    private val sendErrorFlow = MutableStateFlow<String?>(null)
    val sendError: StateFlow<String?> = sendErrorFlow

    /** The message the widget's row tap asked to open, consumed once by the screen. */
    val pendingOpen = MutableStateFlow<String?>(null)

    fun refresh() = store.act {
        adopt(runCatching { store.bridge.mail() }.getOrNull())
    }

    suspend fun adopt(text: String?): MailState? {
        val next = text?.let { runCatching { parseMail(it) }.getOrNull() } ?: return stateFlow.value
        stateFlow.value = next
        store.prefs.lastMail = text
        store.prefs.lastMailPalette = json.encodeToString(store.palette.value)
        MailWidget.update(store.appContext, next, store.palette.value)
        return next
    }

    /** The inbox long poll saw the bridge's mail change number move. */
    fun onSignal() = store.act {
        val before = stateFlow.value?.let { it.countUnread(store.prefs.mailFolders.value) } ?: 0
        val next = adopt(runCatching { store.bridge.mail() }.getOrNull()) ?: return@act
        val after = next.countUnread(store.prefs.mailFolders.value)
        if (after > before && store.prefs.mailNotify.value) {
            val newest = next.visibleMessages(store.prefs.mailFolders.value).filter { it.unread }.maxByOrNull { it.date }
            Alerts.postMail(store.appContext, after - before, newest?.from ?: "", newest?.subject ?: "")
        }
    }

    fun open(id: String) {
        detailFlow.value = null
        store.act { detailFlow.value = runCatching { store.bridge.mailMessage(id) }.getOrNull() }
    }

    fun send(to: String, subject: String, text: String, onSent: () -> Unit) {
        if (sendingFlow.value) return
        sendingFlow.value = true
        sendErrorFlow.value = null
        store.act {
            val result = runCatching { store.bridge.mailSend(to, subject, text) }.getOrNull()
            sendingFlow.value = false
            if (result?.sent == true) onSent() else sendErrorFlow.value = result?.error ?: "the desktop did not answer"
        }
    }
}
