package ac.mvr.phone.state

import ac.mvr.phone.logic.ViewKind
import ac.mvr.phone.logic.fileName
import ac.mvr.phone.logic.knownType
import ac.mvr.phone.logic.officeKind
import ac.mvr.phone.logic.percent
import ac.mvr.phone.logic.viewKind
import ac.mvr.phone.net.Http
import ac.mvr.phone.net.ShareItem
import android.net.Uri
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.RequestBody.Companion.asRequestBody
import java.io.File
import java.io.IOException
import java.io.OutputStream

// What the viewer shows. `source` is the file as it came, for "open with another
// app"; `shown` is what is drawn, which for an Office document is its PDF.
class Viewing(val name: String, val mime: String?, val kind: ViewKind, val source: Uri, val shown: Uri = source, val said: Said = Said())

// Words instead of a picture: the file's own text, or why it cannot be shown.
class Said(val text: Viewed? = null, val problem: String? = null)

typealias Fetch = suspend (out: OutputStream, onProgress: (Long, Long) -> Unit) -> Unit

// The one place a file is opened in the app, whatever brought it here. The view
// itself is mounted once, over every screen, by MainActivity.
class ViewerStore(private val store: Store) {
    private val files by lazy { OpenedFiles(store.appContext) }

    private val openingFlow = MutableStateFlow<Map<String, Int>>(emptyMap())
    val opening: StateFlow<Map<String, Int>> = openingFlow

    private val viewingFlow = MutableStateFlow<Viewing?>(null)
    val viewing: StateFlow<Viewing?> = viewingFlow

    fun close() {
        viewingFlow.value = null
    }

    // A file on the desktop by its path; a relative one is taken from `directory`.
    fun openDesk(path: String, directory: String? = null): Job = open(path, fileName(path)) { out, onProgress ->
        store.code.claudeClient().fetch(path, directory, out, onProgress)
    }

    // A received file never changes, so one already fetched opens without the desktop.
    fun openReceived(item: ShareItem): Job = open(ShareStore.receivedKey(item.id), item.shown, item.mime, keep = true) { out, onProgress ->
        store.share.client.save(item.id, out, onProgress)
    }

    // `key` names the file in `opening` while it is on its way; `keep` shows a copy fetched before.
    fun open(key: String, name: String, mime: String? = null, keep: Boolean = false, fetch: Fetch): Job = store.act {
        opening(key) {
            val target = withContext(Dispatchers.IO) { files.slot(key, name) }
            if (!keep || !target.exists()) files.fill(target) { out -> fetch(out) { done, total -> progress(key, percent(done, total)) } }
            show(name, knownType(mime, files.mimeOf(name)), Uri.fromFile(target), target)
        }
    }

    // A file another app on the phone handed over. Pictures and media are read where
    // they are; the rest is copied, since a page renderer needs a file it can seek in.
    fun openShared(uri: Uri, said: String?): Job = store.act {
        opening(uri.toString()) {
            val (name, type) = withContext(Dispatchers.IO) { store.share.files.named(uri) }
            val mime = knownType(type, null) ?: knownType(said?.takeIf { '*' !in it }, files.mimeOf(name))
            if (viewKind(name, mime) in READ_IN_PLACE) {
                viewingFlow.value = Viewing(name, mime, viewKind(name, mime), uri)
                return@opening
            }
            val target = withContext(Dispatchers.IO) { files.slot(uri.toString(), name) }
            files.fill(target) { out -> files.copy(uri, name, out) }
            show(name, mime, Uri.fromFile(target), target)
        }
    }

    fun openElsewhere(viewing: Viewing) {
        store.act { files.view(viewing.source, viewing.name, viewing.mime, choose = true) }
    }

    private suspend fun show(name: String, mime: String?, uri: Uri, file: File) {
        when (val kind = viewKind(name, mime)) {
            // Pages may carry scripts, so they go to the browser rather than run inside this app.
            ViewKind.WEB -> files.view(uri, name, mime)
            ViewKind.OFFICE -> viewingFlow.value = officePages(name, mime, uri, file)
            ViewKind.TEXT -> {
                val text = withContext(Dispatchers.IO) { files.text(file) }
                viewingFlow.value = Viewing(name, mime, if (text == null) ViewKind.OTHER else kind, uri, said = Said(text = text))
            }
            else -> viewingFlow.value = Viewing(name, mime, kind, uri)
        }
    }

    // LibreOffice on the desktop turns the document into pages; without it the file can still go to another app.
    private suspend fun officePages(name: String, mime: String?, uri: Uri, file: File): Viewing {
        val pages = File(file.parentFile, "pages.pdf")
        return try {
            withTimeoutOrNull(DESKTOP_WAIT_MS) { store.reachable.first { it } }
            val body = file.asRequestBody("application/octet-stream".toMediaType())
            val url = store.bridgeUrl + "/api/office/pdf?kind=" + officeKind(name, mime)
            readable { files.fill(pages) { out -> Http.download(url, out, { _, _ -> }, body = body) } }
            Viewing(name, mime, ViewKind.PDF, uri, shown = Uri.fromFile(pages))
        } catch (err: IOException) {
            Viewing(name, mime, ViewKind.OTHER, uri, said = Said(problem = "the desktop turns documents into pages, and it did not answer (${err.message})"))
        } catch (err: IllegalStateException) {
            Viewing(name, mime, ViewKind.OTHER, uri, said = Said(problem = err.message))
        }
    }

    private suspend fun opening(key: String, block: suspend () -> Unit) {
        if (key in openingFlow.value) return
        progress(key, 0)
        try {
            block()
        } finally {
            openingFlow.value -= key
        }
    }

    private fun progress(key: String, percent: Int) {
        openingFlow.value += key to percent
    }

    private companion object {
        val READ_IN_PLACE = setOf(ViewKind.IMAGE, ViewKind.VIDEO, ViewKind.AUDIO)
        const val DESKTOP_WAIT_MS = 15_000L
    }
}
