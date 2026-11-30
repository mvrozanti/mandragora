package ac.mvr.phone.state

import android.net.Uri
import ac.mvr.phone.logic.LinkKind
import ac.mvr.phone.logic.SharedLink
import ac.mvr.phone.logic.newestFirst
import ac.mvr.phone.logic.percent
import ac.mvr.phone.logic.sentSaid
import ac.mvr.phone.net.ShareClient
import ac.mvr.phone.net.ShareItem
import ac.mvr.phone.net.StreamBody
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import java.io.IOException

data class Sending(val name: String, val done: Long, val total: Long, val left: Int)

class ShareStore(private val store: Store) {
    private val client = ShareClient { store.bridgeUrl + "/api/share" }
    val files = ShareFiles(store.appContext)

    private val receivedFlow = MutableStateFlow<List<ShareItem>?>(null)
    val received: StateFlow<List<ShareItem>?> = receivedFlow

    private val linksFlow = MutableStateFlow<List<SharedLink>?>(null)
    val links: StateFlow<List<SharedLink>?> = linksFlow

    private val freshFlow = MutableStateFlow(false)
    val fresh: StateFlow<Boolean> = freshFlow

    private val sendingFlow = MutableStateFlow<Sending?>(null)
    val sending: StateFlow<Sending?> = sendingFlow

    private val workingFlow = MutableStateFlow<Map<String, Int>>(emptyMap())
    val working: StateFlow<Map<String, Int>> = workingFlow

    private val savedFlow = MutableStateFlow<Map<String, Uri>>(emptyMap())
    val saved: StateFlow<Map<String, Uri>> = savedFlow

    private val armedFlow = MutableStateFlow<String?>(null)
    val armed: StateFlow<String?> = armedFlow

    val said = MutableStateFlow<String?>(null)

    private var armJob: Job? = null

    suspend fun refresh() {
        runCatching {
            val got = client.received()
            val made = client.files().map { SharedLink(LinkKind.FILE, it.id, it.shown, it.size, it.ts) }
            val texts = client.texts().map { SharedLink(LinkKind.TEXT, it.id, it.name.ifBlank { "text" }, it.size, it.ts) }
            receivedFlow.value = got
            linksFlow.value = newestFirst(made + texts)
        }.onFailure { freshFlow.value = false }.getOrThrow()
        freshFlow.value = true
    }

    fun send(uris: List<Uri>, message: String = ""): Job = store.act {
        if (uris.isEmpty() || sendingFlow.value != null) return@act
        sendingFlow.value = Sending("", 0, 0, uris.size)
        val made = ArrayList<String>()
        val names = ArrayList<String>()
        var failed = 0
        try {
            withTimeoutOrNull(DESKTOP_WAIT_MS) { store.reachable.first { it } }
            uris.forEachIndexed { index, uri ->
                runCatching { sendOne(uri, message.trim(), uris.size - index - 1) }
                    .onSuccess { (name, url) ->
                        names.add(name)
                        made.add(url)
                    }
                    .onFailure { err ->
                        failed++
                        store.report(err)
                    }
            }
        } finally {
            sendingFlow.value = null
        }
        if (made.isNotEmpty()) files.copy(made.joinToString("\n"))
        said.value = sentSaid(names, failed)
        runCatching { refresh() }
    }

    private suspend fun sendOne(uri: Uri, message: String, left: Int): Pair<String, String> {
        val picked = withContext(Dispatchers.IO) { files.pick(uri) }
        try {
            if (picked.length <= 0) throw IOException("${picked.name} is empty")
            sendingFlow.value = Sending(picked.name, 0, picked.length, left)
            val body = StreamBody(picked.type, picked.length, picked::open) { done -> sendingFlow.value = Sending(picked.name, done, picked.length, left) }
            return picked.name to client.drop(picked.name, body, message).url
        } finally {
            picked.release()
        }
    }

    fun paste(text: String): Job = store.act {
        val body = text.trim()
        if (body.isEmpty()) return@act
        withTimeoutOrNull(DESKTOP_WAIT_MS) { store.reachable.first { it } }
        val made = client.paste(body)
        files.copy(made.url)
        said.value = "link copied · ${body.lineSequence().first().take(40)}"
        runCatching { refresh() }
    }

    fun copyLink(link: SharedLink) {
        files.copy(link.url)
        said.value = "link copied · ${link.name}"
    }

    fun save(item: ShareItem): Job = store.act {
        val known = savedFlow.value[item.id]
        if (known != null) {
            if (!files.view(known, item.mime)) said.value = "in Download · nothing on the phone opens it"
            return@act
        }
        if (item.id in workingFlow.value) return@act
        workingFlow.value = workingFlow.value + (item.id to 0)
        try {
            val uri = withContext(Dispatchers.IO) {
                files.intoDownloads(item.shown, item.mime) { out ->
                    client.save(item.id, out) { done, total -> workingFlow.value = workingFlow.value + (item.id to percent(done, total)) }
                }
            }
            savedFlow.value = savedFlow.value + (item.id to uri)
            said.value = "saved to Download · ${item.shown}"
            files.view(uri, item.mime)
        } finally {
            workingFlow.value = workingFlow.value - item.id
        }
    }

    fun tapDelete(key: String) {
        if (armedFlow.value == key) {
            disarm()
            forget(key)
            return
        }
        armedFlow.value = key
        armJob?.cancel()
        armJob = store.scope.launch {
            delay(4_000)
            if (armedFlow.value == key) armedFlow.value = null
        }
    }

    fun disarm() {
        armJob?.cancel()
        armedFlow.value = null
    }

    private fun forget(key: String): Job = store.act {
        val (kind, id) = key.split(":", limit = 2).let { it[0] to it[1] }
        workingFlow.value = workingFlow.value + (key to 0)
        try {
            if (kind == RECEIVED) {
                client.forgetReceived(id)
                receivedFlow.value = receivedFlow.value?.filterNot { it.id == id }
                said.value = "deleted from share.mvr.ac"
            } else {
                client.forgetLink(kind, id)
                linksFlow.value = linksFlow.value?.filterNot { it.key == key }
                said.value = "link revoked"
            }
        } finally {
            workingFlow.value = workingFlow.value - key
        }
        runCatching { refresh() }
    }

    companion object {
        const val RECEIVED = "r"
        private const val DESKTOP_WAIT_MS = 15_000L

        fun receivedKey(id: String): String = "$RECEIVED:$id"
    }
}
