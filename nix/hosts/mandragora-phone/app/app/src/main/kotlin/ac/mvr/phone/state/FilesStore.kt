package ac.mvr.phone.state

import ac.mvr.phone.logic.percent
import ac.mvr.phone.net.DeskFile
import ac.mvr.phone.net.DeskFolder
import ac.mvr.phone.net.Unreachable
import android.webkit.MimeTypeMap
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.IOException

class Found(val query: String, val folder: DeskFolder)

class Scroll(val index: Int, val offset: Int)

// The desktop's folders. Each one seen is kept, so going back is instant and
// the last known list stays up while the desktop is away.
class FilesStore(private val store: Store) {
    private val phone by lazy { ShareFiles(store.appContext) }
    private val seen = HashMap<String, DeskFolder>()
    private val trail = ArrayDeque<String>()
    private var searching: Job? = null
    val scrolls = HashMap<String, Scroll>()

    private val homeFlow = MutableStateFlow<DeskFolder?>(null)
    val home: StateFlow<DeskFolder?> = homeFlow

    private val pathFlow = MutableStateFlow("")
    val path: StateFlow<String> = pathFlow

    private val folderFlow = MutableStateFlow<DeskFolder?>(null)
    val folder: StateFlow<DeskFolder?> = folderFlow

    private val errorFlow = MutableStateFlow<String?>(null)
    val error: StateFlow<String?> = errorFlow

    private val queryFlow = MutableStateFlow("")
    val query: StateFlow<String> = queryFlow

    private val foundFlow = MutableStateFlow<Found?>(null)
    val found: StateFlow<Found?> = foundFlow

    private val savingFlow = MutableStateFlow<Map<String, Int>>(emptyMap())
    val saving: StateFlow<Map<String, Int>> = savingFlow

    private val savedFlow = MutableStateFlow<Set<String>>(emptySet())
    val saved: StateFlow<Set<String>> = savedFlow

    val showHidden = MutableStateFlow(false)

    suspend fun refreshHome() {
        homeFlow.value = store.code.claudeClient().files("").also { seen[it.path] = it }
    }

    /** Starts over at [path] (empty is home): back from there leaves the screen. */
    fun start(path: String) {
        trail.clear()
        show(path)
    }

    fun open(path: String) {
        if (path == pathFlow.value) {
            search("")
            return
        }
        trail.addLast(pathFlow.value)
        show(path)
    }

    /** False when there is nowhere left to go back to. */
    fun back(): Boolean {
        val searched = queryFlow.value.isNotEmpty()
        val before = if (searched) null else trail.removeLastOrNull()
        if (searched) search("")
        if (before != null) show(before)
        return searched || before != null
    }

    private fun show(path: String) {
        search("")
        pathFlow.value = path
        folderFlow.value = seen[path] ?: homeFlow.value?.takeIf { path.isEmpty() }
        errorFlow.value = null
        store.scope.launch { refresh() }
    }

    suspend fun refresh() {
        val asked = pathFlow.value
        val result = try {
            Result.success(store.code.claudeClient().files(asked))
        } catch (err: IOException) {
            Result.failure(err)
        }
        result.onSuccess {
            seen[it.path] = it
            if (it.path == it.home) homeFlow.value = it
        }
        if (pathFlow.value != asked) return
        errorFlow.value = result.exceptionOrNull()?.let { if (it is Unreachable) "the desktop does not answer" else store.code.humanize(it).message }
        result.onSuccess {
            pathFlow.value = it.path
            folderFlow.value = it
        }
    }

    fun search(text: String) {
        queryFlow.value = text
        searching?.cancel()
        val wanted = text.trim()
        if (wanted.isEmpty()) {
            foundFlow.value = null
            return
        }
        searching = run {
            delay(TYPING_MS)
            foundFlow.value = Found(wanted, store.code.claudeClient().searchFiles(pathFlow.value, wanted))
        }
    }

    fun save(file: DeskFile): Job = run {
        if (file.path in savingFlow.value) return@run
        savingFlow.update { it + (file.path to 0) }
        try {
            val mime = MimeTypeMap.getSingleton().getMimeTypeFromExtension(file.name.substringAfterLast('.', "").lowercase()) ?: "application/octet-stream"
            withContext(Dispatchers.IO) {
                phone.intoDownloads(file.name, mime) { out ->
                    store.code.claudeClient().fetch(file.path, null, out) { done, _ -> savingFlow.update { it + (file.path to percent(done, file.size)) } }
                }
            }
            savedFlow.update { it + file.path }
        } finally {
            savingFlow.update { it - file.path }
        }
    }

    private fun run(block: suspend () -> Unit): Job = store.scope.launch {
        try {
            block()
        } catch (err: CancellationException) {
            throw err
        } catch (err: IOException) {
            store.report(store.code.humanize(err))
        }
    }

    private companion object {
        const val TYPING_MS = 250L
    }
}
