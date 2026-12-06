package ac.mvr.phone.state

import android.content.ClipData
import android.content.ClipboardManager
import ac.mvr.phone.net.ClipboardState
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch

class ClipboardStore(private val store: Store) {
    private val stateFlow = MutableStateFlow<ClipboardState?>(null)
    val state: StateFlow<ClipboardState?> = stateFlow

    private val pushingFlow = MutableStateFlow(false)
    val pushing: StateFlow<Boolean> = pushingFlow

    private val copiedFlow = MutableStateFlow(false)
    val copied: StateFlow<Boolean> = copiedFlow

    private val clipboard: ClipboardManager?
        get() = store.appContext.getSystemService(ClipboardManager::class.java)

    suspend fun refresh() {
        stateFlow.value = store.bridge.clipboard()
    }

    fun set(text: String) = store.act {
        pushingFlow.value = true
        try {
            store.bridge.setClipboard(text)
            stateFlow.value = store.bridge.clipboard()
        } finally {
            pushingFlow.value = false
        }
    }

    suspend fun mirrorTick() {
        val remote = store.bridge.clipboard()
        val previous = stateFlow.value
        if (previous != null && remote.rev == previous.rev) return
        stateFlow.value = remote
        writePhone(remote.text)
    }

    fun copyToPhone() {
        val text = stateFlow.value?.text ?: return
        writePhone(text)
        copiedFlow.value = true
        store.scope.launch {
            delay(1_200)
            copiedFlow.value = false
        }
    }

    fun readPhone(): String? {
        val clip = clipboard?.primaryClip ?: return null
        return clip.takeIf { it.itemCount > 0 }
            ?.getItemAt(0)
            ?.coerceToText(store.appContext)
            ?.toString()
            ?.takeIf { it.isNotEmpty() }
    }

    private fun writePhone(text: String) {
        val clip = clipboard ?: return
        clip.setPrimaryClip(ClipData.newPlainText("mandragora", text))
    }
}
