package ac.mvr.phone.state

import ac.mvr.phone.logic.knownType
import ac.mvr.phone.logic.mailFileKey
import ac.mvr.phone.logic.mailFileName
import ac.mvr.phone.logic.percent
import ac.mvr.phone.net.MailFile
import android.net.Uri
import android.webkit.MimeTypeMap
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import java.io.File

// The pictures and files a message carries. Each is fetched once and kept in the
// cache for a day, so what is on the screen can be saved or shared off the tailnet.
class MailFiles(private val store: Store) {
    private val opened by lazy { OpenedFiles(store.appContext) }
    private val fetching = HashMap<String, Mutex>()

    private val saidFlow = MutableStateFlow<Map<String, String>>(emptyMap())

    /** What is happening to a file, by its [mailFileKey]: how much of it is here, or what was just done. */
    val said: StateFlow<Map<String, String>> = saidFlow

    fun nameOf(file: MailFile): String =
        mailFileName(file.name, file.type, MimeTypeMap.getSingleton().getExtensionFromMimeType(file.type))

    private fun typeOf(file: MailFile): String? = knownType(file.type, opened.mimeOf(nameOf(file)))

    suspend fun fetch(id: String, file: MailFile, onProgress: (Int) -> Unit = {}): File {
        val key = mailFileKey(id, file.part)
        return fetching.getOrPut(key) { Mutex() }.withLock {
            val target = withContext(Dispatchers.IO) { opened.slot(key, nameOf(file)) }
            if (!target.exists()) opened.fill(target) { out ->
                store.bridge.mailFile(id, file.part, out) { done, total -> onProgress(percent(done, total)) }
            }
            target
        }
    }

    // The viewer looks under the same key, so it finds the copy fetched here.
    fun open(id: String, file: MailFile) = having(id, file) {
        store.viewer.open(mailFileKey(id, file.part), nameOf(file), file.type, keep = true) { out, onProgress -> store.bridge.mailFile(id, file.part, out, onProgress) }
        null
    }

    fun openElsewhere(id: String, file: MailFile) = having(id, file) { here ->
        opened.view(Uri.fromFile(here), nameOf(file), typeOf(file), choose = true)
        null
    }

    fun share(id: String, file: MailFile) = having(id, file) { here ->
        opened.share(here, typeOf(file))
        null
    }

    fun copy(id: String, file: MailFile) = having(id, file) { here ->
        opened.copy(here, typeOf(file))
        "copied"
    }

    fun save(id: String, file: MailFile) = having(id, file) { here ->
        withContext(Dispatchers.IO) {
            store.share.files.intoDownloads(nameOf(file), typeOf(file) ?: "application/octet-stream") { out -> here.inputStream().use { it.copyTo(out) } }
        }
        "saved to Download"
    }

    // Fetches the file, does [what] with it and shows what that answers for a moment.
    private fun having(id: String, file: MailFile, what: suspend (File) -> String?) {
        val key = mailFileKey(id, file.part)
        store.act {
            var done: String? = null
            try {
                done = what(fetch(id, file) { share -> say(key, "$share%") })
            } finally {
                say(key, done)
            }
            delay(SAID_MS)
            saidFlow.update { if (done != null && it[key] == done) it - key else it }
        }
    }

    private fun say(key: String, text: String?) = saidFlow.update { if (text == null) it - key else it + (key to text) }

    private companion object {
        const val SAID_MS = 4_000L
    }
}
