package ac.mvr.phone.state

import ac.mvr.phone.net.CodeAccess
import ac.mvr.phone.net.CodeCommand
import ac.mvr.phone.net.CodeClient
import ac.mvr.phone.net.CodeEntry
import ac.mvr.phone.net.CodeEvent
import ac.mvr.phone.net.CodeMessage
import ac.mvr.phone.net.CodePart
import ac.mvr.phone.net.CodeProvider
import ac.mvr.phone.net.CodeProject
import ac.mvr.phone.net.CodeProviders
import ac.mvr.phone.net.CodeSession
import ac.mvr.phone.net.CodeStatus
import ac.mvr.phone.net.CodeTime
import ac.mvr.phone.net.CodeUsage
import ac.mvr.phone.net.DirList
import ac.mvr.phone.net.ZoxideList
import ac.mvr.phone.net.ScreenAsk
import ac.mvr.phone.net.SessionSettings
import ac.mvr.phone.logic.Draft
import ac.mvr.phone.logic.Drafts
import ac.mvr.phone.logic.Grace
import ac.mvr.phone.logic.NEW_DRAFT
import ac.mvr.phone.logic.Pending
import ac.mvr.phone.logic.before
import ac.mvr.phone.logic.fileName
import ac.mvr.phone.logic.SHARED_DRAFT
import ac.mvr.phone.logic.mergedStatus
import ac.mvr.phone.logic.privateFolder
import ac.mvr.phone.logic.squeezed
import ac.mvr.phone.logic.stillPending
import ac.mvr.phone.logic.voiceLine
import ac.mvr.phone.logic.withBackground
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import ac.mvr.phone.net.MessageError
import ac.mvr.phone.net.PermissionAsk
import ac.mvr.phone.net.QuestionAsk
import ac.mvr.phone.net.json
import kotlinx.coroutines.Job
import kotlinx.coroutines.async
import kotlinx.coroutines.awaitAll
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.isActive
import ac.mvr.phone.logic.sharedLabel
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.decodeFromJsonElement
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import java.io.IOException

data class CodeModel(val backend: String, val providerID: String, val modelID: String, val contextLimit: Int? = null) {
    val label: String
        get() = when {
            backend == "claude" && providerID == "claude" -> if (modelID == "default") "claude" else modelID
            backend == "claude" -> "$providerID ${modelID.substringAfterLast('-')}"
            else -> "$backend · ${modelID.removePrefix("$providerID-")}"
        }

    val key: String get() = "$backend/$providerID/$modelID"

    // `contextLimit` is derived metadata, not identity: two models are the same
    // model regardless of whether the limit was resolved for one of them.
    override fun equals(other: Any?): Boolean =
        other is CodeModel && other.backend == backend && other.providerID == providerID && other.modelID == modelID

    override fun hashCode(): Int = key.hashCode()
}

fun parseModel(value: String?): CodeModel? {
    val parts = value?.split('/', limit = 3) ?: return null
    if (parts.size != 3 || parts.any { it.isEmpty() }) return null
    return CodeModel(parts[0], parts[1], parts[2])
}

private fun contextLimitOf(provider: CodeProvider?, modelID: String): Int? =
    provider?.models?.get(modelID)?.get("limit")?.jsonObject?.get("context")?.jsonPrimitive?.intOrNull

const val TRANSCRIPT_PAGE = 80
private const val PRESS_PATIENCE_MS = 20_000L

private val errorText = Regex("\"error\":\\s*\"([^\"]+)\"")

class CodeStore(private val store: Store) {
    private val clients = HashMap<String, CodeClient>()

    private fun backends(): List<CodeAccess> = store.config.value?.code?.backends ?: emptyList()

    private fun client(id: String): CodeClient? {
        val access = backends().firstOrNull { it.id == id } ?: return null
        return clients.getOrPut(id) {
            CodeClient(id, { "http://${store.desktopIp}:${backends().firstOrNull { it.id == id }?.port ?: access.port}" }, { backends().firstOrNull { it.id == id } })
        }
    }

    private val sessionsFlow = MutableStateFlow<List<CodeSession>>(emptyList())
    val sessions: StateFlow<List<CodeSession>> = sessionsFlow

    private val statusFlow = MutableStateFlow<Map<String, CodeStatus>>(emptyMap())
    val statuses: StateFlow<Map<String, CodeStatus>> = statusFlow
    private val statusTold = HashMap<String, Long>()
    private var statusTurn = 0L

    private fun tell(sessionID: String, status: CodeStatus?) {
        statusTold[sessionID] = ++statusTurn
        statusFlow.value = if (status == null || (status.type == "idle" && !status.limited)) statusFlow.value - sessionID else statusFlow.value + (sessionID to status)
    }

    private val projectsFlow = MutableStateFlow<List<CodeProject>>(emptyList())
    val projects: StateFlow<List<CodeProject>> = projectsFlow

    private val currentFlow = MutableStateFlow<CodeSession?>(null)
    val current: StateFlow<CodeSession?> = currentFlow

    val newIn = MutableStateFlow<String?>(null)

    private val entriesFlow = MutableStateFlow<List<CodeEntry>>(emptyList())
    val entries: StateFlow<List<CodeEntry>> = entriesFlow

    private val asksFlow = MutableStateFlow<List<PermissionAsk>>(emptyList())
    val asks: StateFlow<List<PermissionAsk>> = asksFlow

    private val questionsFlow = MutableStateFlow<List<QuestionAsk>>(emptyList())
    val questions: StateFlow<List<QuestionAsk>> = questionsFlow

    private val screensFlow = MutableStateFlow<List<ScreenAsk>>(emptyList())
    val screens: StateFlow<List<ScreenAsk>> = screensFlow

    private val providersFlow = MutableStateFlow<Map<String, CodeProviders>>(emptyMap())
    val providers: StateFlow<Map<String, CodeProviders>> = providersFlow

    private val modelFlow = MutableStateFlow(parseModel(store.prefs.codeModel))
    val model: StateFlow<CodeModel?> = modelFlow

    private val settingsFlow = MutableStateFlow(SessionSettings())
    val settings: StateFlow<SessionSettings> = settingsFlow
    private var settingsFor: String? = null

    private fun adoptSettings(session: CodeSession, found: SessionSettings) {
        if (currentFlow.value?.id != session.id) return
        settingsFlow.value = found
        if (found.providerID != null && found.modelID != null) settingsFor = session.id
        followModel(session, entriesFlow.value)
    }

    private val pageFlow = MutableStateFlow(TRANSCRIPT_PAGE)
    private val moreFlow = MutableStateFlow(false)
    val more: StateFlow<Boolean> = moreFlow
    val earlierLoading = MutableStateFlow(false)
    private var loadedFor: String? = null

    private fun shown(session: CodeSession, list: List<CodeEntry>, limit: Int) {
        entriesFlow.value = list
        moreFlow.value = list.size >= limit
        loadedFor = session.id
        followModel(session, list)
        reconcile()
    }

    private val liveFlow = MutableStateFlow(false)
    val live: StateFlow<Boolean> = liveFlow

    private val freshFlow = MutableStateFlow(false)
    val fresh: StateFlow<Boolean> = freshFlow

    private val commandsFlow = MutableStateFlow<List<CodeCommand>>(emptyList())
    val commands: StateFlow<List<CodeCommand>> = commandsFlow
    val lookingUpCommands = MutableStateFlow(false)
    private val commandsKnown = HashMap<String, List<CodeCommand>>()
    private var commandsKey: String? = null

    suspend fun loadCommands(backend: String, dir: String?) {
        val folder = dir ?: store.prefs.lastCodeDir ?: "/home/m"
        val key = backend + "\n" + folder
        commandsKey = key
        commandsFlow.value = commandsKnown[key].orEmpty()
        val client = client(backend)
        if (client == null) {
            lookingUpCommands.value = false
            return
        }
        lookingUpCommands.value = true
        try {
            val listed = attempt { client.commands(folder) }.getOrNull() ?: return
            commandsKnown[key] = listed
            if (commandsKey == key) commandsFlow.value = listed
        } finally {
            if (commandsKey == key) lookingUpCommands.value = false
        }
    }

    val draft = MutableStateFlow("")
    val replaced = MutableSharedFlow<Pair<String, Boolean>>(extraBufferCapacity = 4)

    private fun replaceDraft(text: String, focus: Boolean = true) {
        draft.value = text
        replaced.tryEmit(text to focus)
    }

    private val drafts = Drafts<Attachment>()

    private fun box(): Draft<Attachment> = Draft(draft.value, attachments.value)

    private fun fill(next: Draft<Attachment>?, focus: Boolean = true) {
        if (next == null) return
        if (next.text != draft.value) replaceDraft(next.text, focus)
        attachments.value = next.files
        uploading.value = drafts.uploading
    }

    private fun showDraft(key: String) = fill(drafts.show(key, box()), focus = false)

    private var loadJob: Job? = null
    private var syncJob: Job? = null
    private var syncAgain = false
    private var listJob: Job? = null

    data class Attachment(val path: String, val thumb: android.graphics.Bitmap?, val picture: Boolean = true) {
        val name: String get() = path.substringAfterLast('/')
        val line: String get() = (if (picture) PICTURE_LINE else FILE_LINE) + path
    }

    companion object {
        const val PICTURE_LINE = "Attached picture: "
        const val FILE_LINE = "Attached file: "
        const val PICTURE_ONLY = "Look at the attached picture."
        const val FILE_ONLY = "Look at the attached file."
        const val FILE_LIMIT = 30 * 1024 * 1024
        val sentThumbs = androidx.compose.runtime.mutableStateMapOf<String, android.graphics.Bitmap>()

        fun split(body: String): Pair<String, List<Attachment>> {
            val lines = body.lines()
            val attached = lines.mapNotNull { line ->
                when {
                    line.startsWith(PICTURE_LINE) -> line.removePrefix(PICTURE_LINE).trim().let { Attachment(it, sentThumbs[it]) }
                    line.startsWith(FILE_LINE) -> Attachment(line.removePrefix(FILE_LINE).trim(), null, picture = false)
                    else -> null
                }
            }
            val words = lines.filterNot { it.startsWith(PICTURE_LINE) || it.startsWith(FILE_LINE) || voiceLine(it) }.joinToString("\n").trim()
            return (if (attached.isNotEmpty() && (words == PICTURE_ONLY || words == FILE_ONLY)) "" else words) to attached
        }
    }

    val attachments = MutableStateFlow<List<Attachment>>(emptyList())
    val uploading = MutableStateFlow(false)
    val pending = MutableStateFlow<List<Pending>>(emptyList())

    data class Rewinding(val sessionId: String, val messageId: String, val before: Draft<Attachment>)

    val rewinding = MutableStateFlow<Rewinding?>(null)
    val shared = MutableStateFlow<String?>(null)

    fun receive(uris: List<android.net.Uri>, text: String?) {
        val resolver = store.appContext.contentResolver
        shared.value = sharedLabel(uris.map { resolver.getType(it) ?: "application/octet-stream" }, text)
        drafts.receive(text)
        attachInto(SHARED_DRAFT, uris)
    }

    suspend fun claudeClient(): CodeClient {
        client("claude")?.let { return it }
        kotlinx.coroutines.withTimeoutOrNull(15_000) { store.config.first { config -> config?.code?.backends?.any { it.id == "claude" } == true } }
        return client("claude") ?: throw IOException("desktop unreachable")
    }

    fun attach(uris: List<android.net.Uri>) = attachInto(drafts.shown, uris)

    private class Upload(val into: String) {
        var job: Job? = null
    }

    private val uploads = mutableListOf<Upload>()

    private fun attachInto(into: String, uris: List<android.net.Uri>) {
        if (uris.isEmpty()) return
        val upload = Upload(into)
        uploads += upload
        drafts.count(into, 1)
        uploading.value = drafts.uploading
        upload.job = run {
            try {
                uris.mapNotNull { uri -> attempt { fill(drafts.add(into, attachOne(uri), box())) }.exceptionOrNull() }.firstOrNull()?.let { throw it }
            } finally {
                ended(upload)
            }
        }
    }

    private fun ended(upload: Upload) {
        if (!uploads.remove(upload)) return
        drafts.count(upload.into, -1)
        uploading.value = drafts.uploading
    }

    // Frees the box at once: the app that serves the file may never let go of
    // the read, and sending waits for the upload.
    fun stopUploads() = uploads.filter { drafts.shows(it.into) }.forEach { upload ->
        upload.job?.cancel()
        ended(upload)
    }

    private suspend fun attachOne(uri: android.net.Uri): Attachment {
        val resolver = store.appContext.contentResolver
        val type = resolver.getType(uri) ?: "application/octet-stream"
        val name = nameOf(uri, type)
        val raw = kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.IO) { readCapped(uri, name) }
        val client = claudeClient()
        // Never re-encode a GIF: shrink() decodes to a single Bitmap and re-encodes
        // as JPEG, which keeps only the first frame and drops the animation. Send
        // the original bytes untouched; the thumbnail still previews the first frame.
        val isGif = type == "image/gif"
        val shrunk = if (!isGif && type.startsWith("image/")) {
            kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.IO) { ac.mvr.phone.play.Artwork.shrink(raw, 2048) }
        } else null
        val bytes = shrunk ?: raw
        val contentType = if (shrunk != null) "image/jpeg" else type
        val path = client.upload(bytes, contentType, name)
        val picture = shrunk != null || isGif
        val thumb = if (picture) kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.IO) { ac.mvr.phone.play.Artwork.decode(bytes, 160) } else null
        if (thumb != null) sentThumbs[path] = thumb
        return Attachment(path, thumb, picture)
    }

    private fun nameOf(uri: android.net.Uri, type: String): String {
        val shown = runCatching {
            store.appContext.contentResolver.query(uri, arrayOf(android.provider.OpenableColumns.DISPLAY_NAME), null, null, null)?.use { c -> if (c.moveToFirst()) c.getString(0) else null }
        }.getOrNull()?.trim()
        if (!shown.isNullOrEmpty()) return shown
        val ext = android.webkit.MimeTypeMap.getSingleton().getExtensionFromMimeType(type)
        return if (ext != null) "file.$ext" else "file"
    }

    private fun readCapped(uri: android.net.Uri, name: String): ByteArray {
        val input = store.appContext.contentResolver.openInputStream(uri) ?: throw IOException("could not read $name")
        return input.use { stream ->
            val out = java.io.ByteArrayOutputStream()
            val buffer = ByteArray(64 * 1024)
            while (true) {
                val n = stream.read(buffer)
                if (n < 0) break
                if (out.size() + n > FILE_LIMIT) throw IOException("$name is over ${FILE_LIMIT / (1024 * 1024)} MB")
                out.write(buffer, 0, n)
            }
            if (out.size() == 0) throw IOException("$name is empty")
            out.toByteArray()
        }
    }

    fun detach(path: String) {
        attachments.value = attachments.value.filter { it.path != path }
    }

    private fun reconcile() {
        val sid = currentFlow.value?.id ?: return
        val users = entriesFlow.value.filter { it.info.role == "user" }.map { entry ->
            entry.info.id to squeezed(entry.parts.filter { it.type == "text" }.mapNotNull { it.text }.joinToString(" "))
        }
        val busy = statusFlow.value.filterValues { it.type == "busy" }.keys
        val left = stillPending(pending.value, sid, users, System.currentTimeMillis(), busy)
        if (left.size != pending.value.size) pending.value = left
    }

    private fun ordered(list: List<CodeSession>): List<CodeSession> =
        list.sortedWith(compareByDescending<CodeSession> { it.time.updated }.thenBy { it.id })

    private fun touch(id: String, at: Long) {
        sessionsFlow.value = ordered(sessionsFlow.value.map { s ->
            if (s.id == id && at > s.time.updated) s.copy(time = s.time.copy(updated = at)).also { it.backend = s.backend } else s
        })
    }

    private fun hidden(directory: String): Boolean = privateFolder(directory, store.prefs.pluginFolders)

    suspend fun find(query: String): List<CodeSession> {
        val client = claudeClient()
        return client.find(query, 80).filterNot { hidden(it.directory) }
    }

    private val usageFlow = MutableStateFlow<CodeUsage?>(null)
    val usage: StateFlow<CodeUsage?> = usageFlow

    suspend fun refreshUsage() {
        val client = claudeClient()
        usageFlow.value = client.usage()
    }

    suspend fun watchList() {
        while (currentCoroutineContext().isActive) {
            val client = client("claude")
            if (client == null) {
                delay(3_000)
                continue
            }
            try {
                client.events(null).collect { event -> listEvent(event) }
            } catch (err: Exception) {
            }
            delay(3_000)
        }
    }

    private fun listEvent(event: CodeEvent) {
        val p = event.properties
        val sessionID = p["sessionID"]?.jsonPrimitive?.contentOrNull ?: return
        when (event.type) {
            "transcript.changed" -> {
                val updated = p["updated"]?.jsonPrimitive?.contentOrNull?.toLongOrNull()
                if (updated == null || sessionsFlow.value.none { it.id == sessionID }) refreshListSoon() else touch(sessionID, updated)
            }
            "session.status" -> tell(sessionID, p["status"]?.let { runCatching { json.decodeFromJsonElement<CodeStatus>(it) }.getOrNull() } ?: CodeStatus())
            "session.background" -> background(sessionID, p)
            "session.replaced" -> replacedBy(sessionID, p)
        }
    }

    private fun replacedBy(oldId: String, p: JsonObject) {
        val info = p["info"] ?: return
        val session = runCatching { json.decodeFromJsonElement<CodeSession>(info) }.getOrNull() ?: return
        session.backend = "claude"
        replaced(oldId, session)
    }

    private fun background(sessionID: String, p: JsonObject) {
        val raw = p["tasks"] ?: return
        val tasks = runCatching { json.decodeFromJsonElement<List<String>>(raw) }.getOrNull() ?: return
        sessionsFlow.value = sessionsFlow.value.map { if (it.id == sessionID) withBackground(it, tasks) else it }
        currentFlow.value?.takeIf { it.id == sessionID }?.let { currentFlow.value = withBackground(it, tasks) }
    }

    val directory: String? get() = currentFlow.value?.directory ?: newIn.value

    private fun currentClient(): CodeClient? {
        val backend = currentFlow.value?.backend?.ifEmpty { null } ?: modelFlow.value?.backend ?: backends().firstOrNull()?.id ?: return null
        return client(backend)
    }

    // Fetched fresh on every tap, since the session may have rewritten the file since.
    fun openFile(path: String): Job = store.viewer.open(path, fileName(path)) { out, _ ->
        val client = currentClient() ?: throw IOException("desktop unreachable")
        client.fetch(path, directory, out)
    }

    private suspend fun <T> attempt(block: suspend () -> T): Result<T> = try {
        Result.success(block())
    } catch (err: kotlinx.coroutines.CancellationException) {
        throw err
    } catch (err: Exception) {
        Result.failure(err)
    }

    private class Listing(val backend: String, val projects: List<CodeProject>, val sessions: List<CodeSession>, val statuses: Map<String, CodeStatus>)

    private val listed = HashMap<String, Set<String>>()

    private suspend fun listing(client: CodeClient): Listing = coroutineScope {
        val projects = client.projects().filterNot { hidden(it.worktree) }.sortedByDescending { it.time.updated }
        // The bridge adds every session open on the desktop to any list it gives,
        // so this one has them all, whatever folder they are in.
        val open = async { if (client.id == "claude") attempt { client.sessions(null, 1) }.getOrNull().orEmpty() else emptyList() }
        val perProject = projects.take(6).map { project ->
            async {
                val key = client.id + "\n" + project.worktree
                val list = attempt { client.sessions(project.worktree, 8) }.getOrNull()
                if (list != null) listed[key] = list.map { it.id }.toSet()
                val sessions = list ?: listed[key].orEmpty().let { was -> sessionsFlow.value.filter { it.backend == client.id && it.id in was } }
                sessions to attempt { client.status(project.worktree) }.getOrNull()
            }
        }.awaitAll()
        val kept = perProject.filter { it.second == null }.flatMap { it.first }.mapNotNull { s -> statusFlow.value[s.id]?.let { s.id to it } }.toMap()
        val fresh = perProject.mapNotNull { it.second }.flatMap { it.entries }.associate { it.key to it.value }
        Listing(client.id, projects, perProject.flatMap { it.first } + open.await(), kept + fresh)
    }

    suspend fun refresh() {
        val ids = backends().map { it.id }
        if (ids.isEmpty()) {
            freshFlow.value = false
            throw IOException("desktop unreachable")
        }
        val since = statusTurn
        try {
            val perBackend = coroutineScope {
                ids.mapNotNull { id -> client(id) }.map { client ->
                    async { attempt { listing(client) } }
                }.awaitAll()
            }
            val answered = perBackend.mapNotNull { it.getOrNull() }
            if (answered.isEmpty()) throw perBackend.firstNotNullOfOrNull { it.exceptionOrNull() } ?: IOException("desktop unreachable")
            val failed = ids.filter { id -> answered.none { it.backend == id } }
            val keptSessions = sessionsFlow.value.filter { it.backend in failed }
            val keptStatus = keptSessions.mapNotNull { s -> statusFlow.value[s.id]?.let { s.id to it } }.toMap()
            projectsFlow.value = (answered.flatMap { it.projects } + projectsFlow.value.filter { it.backend in failed }).distinctBy { it.worktree }.sortedByDescending { it.time.updated }
            val visible = (answered.flatMap { it.sessions } + keptSessions).filter { it.parentID == null && !hidden(it.directory) }
            sessionsFlow.value = ordered(visible.distinctBy { it.backend + it.id })
            val polled = keptStatus + answered.flatMap { it.statuses.entries }.associate { it.key to it.value }
            statusFlow.value = mergedStatus(polled, statusFlow.value, statusTold, since)
            currentFlow.value?.let { cur -> sessionsFlow.value.firstOrNull { it.id == cur.id && it.backend == cur.backend }?.let { currentFlow.value = it } }
            freshFlow.value = true
        } catch (err: Exception) {
            freshFlow.value = false
            throw err
        }
    }

    suspend fun enter() {
        // The desktop's model list changes while the app stays in memory.
        if (providersFlow.value.isEmpty()) runCatching { loadProviders() }
        else store.scope.launch { attempt { loadProviders() } }
        if (currentFlow.value != null || newIn.value != null) return
        runCatching { refresh() }
        // He may have opened one himself while the list was slow to come.
        if (currentFlow.value != null || newIn.value != null) return
        val last = store.prefs.lastCodeSession
        val found = sessionsFlow.value.firstOrNull { it.id == last }
        if (found != null) open(found) else startNew()
    }

    private suspend fun loadProviders() {
        val loaded = coroutineScope {
            backends().mapNotNull { access -> client(access.id) }.map { client ->
                async { runCatching { client.id to client.providers() }.getOrNull() }
            }.awaitAll().filterNotNull().toMap()
        }
        if (loaded.isNotEmpty()) providersFlow.value += loaded
        val tuned = currentFlow.value?.backend == "claude"
        if (!tuned && (modelFlow.value == null || choices().none { it == modelFlow.value })) modelFlow.value = choices().firstOrNull()
        currentFlow.value?.let { followModel(it, entriesFlow.value) }
    }

    private fun choices(): List<CodeModel> {
        val ordered = backends().sortedBy { if (it.id == "claude") 0 else 1 }
        return ordered.flatMap { access ->
            val p = providersFlow.value[access.id] ?: return@flatMap emptyList()
            val ids = p.connected.filter { it != "opencode" }.ifEmpty { p.connected }
            ids.flatMap { id ->
                val provider = p.all.firstOrNull { it.id == id }
                val listed = if (access.id == "claude") provider?.models?.keys?.toList().orEmpty() else emptyList()
                listed.ifEmpty { listOfNotNull(p.default[id]) }.map { modelID ->
                    CodeModel(access.id, id, modelID, contextLimitOf(provider, modelID))
                }
            }
        }
    }

    fun modelChoices(): List<CodeModel> {
        val session = currentFlow.value
        val backend = session?.backend?.ifEmpty { null }
        return choices().filter { backend == null || it.backend == backend }
    }

    private fun followModel(session: CodeSession, entries: List<CodeEntry>) {
        if (session.backend == "claude") {
            if (settingsFor != session.id) return
            val chosen = settingsFlow.value
            val match = CodeModel("claude", chosen.providerID ?: return, chosen.modelID ?: return)
            if (modelFlow.value != match) modelFlow.value = match
            return
        }
        val last = entries.lastOrNull { it.info.role == "assistant" && it.info.providerID != null }?.info ?: return
        val options = choices().filter { it.backend == session.backend }
        val match = options.firstOrNull { it.providerID == last.providerID && it.modelID == last.modelID }
            ?: options.firstOrNull { it.providerID == last.providerID }
            ?: return
        if (modelFlow.value != match) modelFlow.value = match
    }

    private fun adjustable(): CodeSession? = currentFlow.value?.takeIf { it.backend == "claude" }

    // What goes to one session goes in order. Every session has its own line:
    // with a shared one, a message that hung held back all the others.
    private class Lane {
        val outbox = Mutex()
        val changes = Mutex()
        var queuedChanges = 0
    }

    private val lanes = HashMap<String, Lane>()

    private fun lane(id: String): Lane = lanes.getOrPut(id) { Lane() }

    private fun change(body: kotlinx.serialization.json.JsonObject) {
        val session = adjustable() ?: return
        val lane = lane(session.id)
        lane.queuedChanges += 1
        run {
            lane.changes.withLock {
                lane.queuedChanges -= 1
                val client = client(session.backend) ?: throw IOException("desktop unreachable")
                val saved = try {
                    client.setSettings(session.id, session.directory, body)
                } catch (err: Exception) {
                    attempt { client.settings(session.id, session.directory) }.getOrNull()?.let { found ->
                        if (lane.queuedChanges == 0) adoptSettings(session, found)
                    }
                    throw err
                }
                if (lane.queuedChanges == 0) adoptSettings(session, saved)
                if (body.containsKey("providerID")) refreshListSoon()
            }
        }
    }

    fun pickModel(choice: CodeModel) {
        modelFlow.value = choice
        store.prefs.codeModel = choice.key
        if (choice.backend != "claude") return
        settingsFlow.value = settingsFlow.value.copy(providerID = choice.providerID, modelID = choice.modelID)
        change(buildJsonObject { put("providerID", choice.providerID); put("modelID", choice.modelID) })
    }

    fun pickMode(mode: String) {
        settingsFlow.value = settingsFlow.value.copy(mode = mode)
        change(buildJsonObject { put("mode", mode) })
    }

    fun pickEffort(effort: String?) {
        settingsFlow.value = settingsFlow.value.copy(effort = effort)
        change(buildJsonObject { put("effort", effort?.let { kotlinx.serialization.json.JsonPrimitive(it) } ?: JsonNull) })
    }

    fun open(session: CodeSession) {
        rewinding.value = null
        showDraft(session.id)
        currentFlow.value = session
        newIn.value = null
        shared.value = null
        if (!hidden(session.directory)) {
            store.prefs.lastCodeSession = session.id
            store.prefs.lastCodeDir = session.directory
        }
        if (session.backend == "claude") modelFlow.value = null
        else if (modelFlow.value?.backend != session.backend) choices().firstOrNull { it.backend == session.backend }?.let { modelFlow.value = it }
        clearView()
        loadJob?.cancel()
        loadJob = run { load(session) }
    }

    private fun clearView() {
        entriesFlow.value = emptyList()
        asksFlow.value = emptyList()
        questionsFlow.value = emptyList()
        screensFlow.value = emptyList()
        settingsFlow.value = SessionSettings()
        settingsFor = null
        loadedFor = null
        pageFlow.value = TRANSCRIPT_PAGE
        moreFlow.value = false
    }

    private fun fetchSettings(session: CodeSession, client: CodeClient) {
        if (session.backend != "claude") return
        store.scope.launch { attempt { client.settings(session.id, session.directory) }.getOrNull()?.let { adoptSettings(session, it) } }
    }

    private suspend fun load(session: CodeSession) {
        val client = client(session.backend) ?: throw IOException("desktop unreachable")
        fetchSettings(session, client)
        val limit = pageFlow.value
        val list = client.messages(session.id, session.directory, limit)
        if (currentFlow.value?.id != session.id) return
        shown(session, list, limit)
        prompts(session, client)
    }

    fun earlier() = run {
        val session = currentFlow.value ?: return@run
        if (earlierLoading.value || !moreFlow.value) return@run
        val client = client(session.backend) ?: throw IOException("desktop unreachable")
        earlierLoading.value = true
        try {
            val limit = pageFlow.value + TRANSCRIPT_PAGE * 2
            val list = client.messages(session.id, session.directory, limit)
            if (currentFlow.value?.id != session.id) return@run
            pageFlow.value = limit
            shown(session, list, limit)
        } finally {
            earlierLoading.value = false
        }
    }

    private suspend fun prompts(session: CodeSession, client: CodeClient) {
        val pending = attempt { client.permissions(session.directory) }.getOrNull()?.filter { it.sessionID == session.id }
        val open = attempt { client.questions(session.directory) }.getOrNull()?.filter { it.sessionID == session.id }
        val shown = attempt { client.screens(session.directory) }.getOrNull()?.filter { it.sessionID == session.id }
        if (currentFlow.value?.id != session.id) return
        pending?.let { asksFlow.value = it }
        open?.let { questionsFlow.value = it }
        shown?.let { screensFlow.value = it }
    }

    private var promptJob: Job? = null

    private fun syncPrompts() {
        val session = currentFlow.value ?: return
        val client = client(session.backend) ?: return
        promptJob?.cancel()
        promptJob = store.scope.launch { prompts(session, client) }
    }

    fun startNew(directory: String? = null) {
        val dir = directory ?: store.prefs.lastCodeDir ?: projectsFlow.value.firstOrNull()?.worktree ?: "/home/m"
        rewinding.value = null
        showDraft(NEW_DRAFT)
        currentFlow.value = null
        shared.value = null
        loadJob?.cancel()
        clearView()
        parseModel(store.prefs.codeModel)?.let { saved -> if (choices().isEmpty() || saved in choices()) modelFlow.value = saved }
        if (modelFlow.value == null) modelFlow.value = choices().firstOrNull()
        newIn.value = dir
        if (!hidden(dir)) store.prefs.lastCodeDir = dir
    }

    suspend fun openIn(backend: String, directory: String) {
        val client = client(backend) ?: throw IOException("desktop unreachable")
        val newest = client.sessions(directory, 10).filter { it.parentID == null }.maxByOrNull { it.time.updated }
        if (newest != null) {
            open(newest)
            return
        }
        if (providersFlow.value.isEmpty()) runCatching { loadProviders() }
        startNew(directory)
        if (modelFlow.value?.backend != backend) modelFlow.value = choices().firstOrNull { it.backend == backend }
    }

    suspend fun directories(path: String): DirList? = attempt { claudeClient().directories(path) }.getOrNull()

    suspend fun zoxideDirs(): ZoxideList? = attempt { claudeClient().zoxide() }.getOrNull()

    fun changeDir(dir: String) = run {
        // Picking a folder from the tune sheet changes where the next session
        // lives; it must not teleport into whatever session was last opened in
        // that folder unless it is the one already on screen.
        if (currentFlow.value?.directory == dir) return@run
        val backend = currentFlow.value?.backend?.ifEmpty { null } ?: modelFlow.value?.backend ?: "claude"
        if (providersFlow.value.isEmpty()) runCatching { loadProviders() }
        startNew(dir)
        if (modelFlow.value?.backend != backend) modelFlow.value = choices().firstOrNull { it.backend == backend }
    }

    internal fun humanize(err: Throwable): Throwable {
        val found = if (err is IOException) errorText.find(err.message ?: "")?.groupValues?.get(1) else null
        return if (found != null) IllegalStateException(found, err) else err
    }

    private fun run(block: suspend () -> Unit): Job = store.scope.launch {
        try { block() } catch (err: kotlinx.coroutines.CancellationException) { throw err } catch (err: Exception) { store.report(humanize(err)) }
    }

    fun send(text: String) = run {
        val typed = text.trim()
        val files = attachments.value
        if (typed.isEmpty() && files.isEmpty()) return@run
        val body = (listOf(typed.ifEmpty { if (files.all { it.picture }) PICTURE_ONLY else FILE_ONLY }) + files.map { it.line }).joinToString("\n")
        val into = drafts.shown
        val rewind = rewinding.value?.takeIf { it.sessionId == currentFlow.value?.id }
        rewinding.value = null
        replaceDraft("")
        attachments.value = attachments.value.filter { it !in files }
        try {
            if (rewind != null) rewound(rewind.messageId, body) else post(body)
        } catch (err: Exception) {
            fill(drafts.putBack(into, typed, files, box()))
            if (rewind != null && currentFlow.value?.id == rewind.sessionId) rewinding.value = rewind
            throw err
        }
    }

    fun resend(body: String) = run { post(body) }

    val boxKey: String get() = drafts.shown

    // Dictated words, for the session they were said to. They go out at once
    // when it is still the one on screen, past whatever was typed meanwhile;
    // otherwise they wait in its box.
    fun dictated(into: String, text: String) {
        when {
            into != drafts.shown -> fill(drafts.putBack(into, text, emptyList(), box()))
            draft.value.isBlank() && attachments.value.isEmpty() -> send(text)
            else -> resend(text)
        }
    }

    // A sentence from voice mode: sent like a typed message, but past the
    // composer, so whatever is half-typed in the box stays there.
    suspend fun talk(body: String) {
        try {
            post(body)
        } catch (err: IOException) {
            throw humanize(err)
        }
    }

    fun retry(messageId: String, body: String) = run { rewound(messageId, body) }

    private suspend fun rewound(messageId: String, body: String) {
        val session = currentFlow.value ?: return
        val client = client(session.backend) ?: throw IOException("desktop unreachable")
        val kept = before(entriesFlow.value, messageId)
        val seen = kept.filter { it.info.role == "user" }.map { it.info.id }.toSet()
        val sent = Pending(System.nanoTime(), session.id, body, System.currentTimeMillis(), seen, false)
        entriesFlow.value = kept
        pending.value = pending.value + sent
        val lane = lane(session.id)
        try {
            lane.outbox.withLock {
                lane.changes.withLock { }
                if (session.backend == "claude") {
                    val branch = client.rewind(session.id, session.directory, messageId, body)
                    pending.value = pending.value.map { if (it.id == sent.id) it.copy(sessionId = branch.session.id, seen = branch.kept.toSet()) else it }
                    replaced(session.id, branch.session)
                    tell(branch.session.id, CodeStatus("busy"))
                } else {
                    client.revert(session.id, session.directory, messageId)
                    val chosen = modelFlow.value?.takeIf { it.backend == session.backend }
                    client.prompt(session.id, session.directory, body, chosen?.providerID, chosen?.modelID)
                    tell(session.id, CodeStatus("busy"))
                }
            }
        } catch (err: Exception) {
            pending.value = pending.value.filter { it.id != sent.id }
            if (currentFlow.value?.id == session.id) syncCurrent()
            throw err
        }
        reconcile()
    }

    private fun replaced(oldId: String, session: CodeSession) {
        if (session.backend.isEmpty()) session.backend = "claude"
        pending.value = pending.value.map { if (it.sessionId == oldId) it.copy(sessionId = session.id) else it }
        lanes.remove(oldId)?.let { lanes.putIfAbsent(session.id, it) }
        if (!hidden(session.directory)) sessionsFlow.value = ordered(listOf(session) + sessionsFlow.value.filter { it.id != oldId && it.id != session.id })
        if (currentFlow.value?.id != oldId) return
        drafts.rename(oldId, session.id)
        if (rewinding.value?.sessionId == oldId) rewinding.value = null
        currentFlow.value = session
        loadedFor = session.id
        settingsFor = null
        if (!hidden(session.directory)) {
            store.prefs.lastCodeSession = session.id
            store.prefs.lastCodeDir = session.directory
        }
        syncCurrent()
    }

    private class Outgoing(val body: String, val target: CodeSession?, val chosen: CodeModel?, val folder: String, val settings: SessionSettings)

    private suspend fun post(body: String) {
        val target = currentFlow.value
        val out = Outgoing(body, target, modelFlow.value, newIn.value ?: store.prefs.lastCodeDir ?: "/home/m", settingsFlow.value)
        val lane = target?.let { lane(it.id) } ?: Lane()
        val early = target?.let { waiting(it, body) }
        try {
            lane.outbox.withLock { deliver(out, early, lane) }
        } catch (err: Exception) {
            early?.let { sent -> pending.value = pending.value.filter { it.id != sent.id } }
            throw err
        }
    }

    private suspend fun waiting(session: CodeSession, body: String): Pending {
        if (loadedFor != session.id) loadJob?.join()
        val here = currentFlow.value?.id == session.id
        val queued = statusFlow.value[session.id]?.type == "busy"
        val seen = if (here) entriesFlow.value.filter { it.info.role == "user" }.map { it.info.id }.toSet() else emptySet()
        return Pending(System.nanoTime(), session.id, body, System.currentTimeMillis(), seen, queued).also { pending.value = pending.value + it }
    }

    fun edit(messageId: String, body: String) {
        val session = currentFlow.value
        val was = rewinding.value?.takeIf { it.sessionId == session?.id }?.before ?: box()
        val (words, attached) = split(body)
        if (session != null) {
            fill(was)
            rewinding.value = Rewinding(session.id, messageId, was)
        }
        fill(drafts.putBack(drafts.shown, words, attached, box()))
    }

    fun cancelEdit() {
        val was = rewinding.value ?: return
        rewinding.value = null
        if (was.sessionId == currentFlow.value?.id) fill(was.before, focus = false)
    }

    // Removes the queued entry and hands its text back to the composer. The
    // message was already sent to the backend (prompt_async queues it while the
    // session is busy), and neither opencode nor claude-bridge exposes a way to
    // drop a single queued prompt, so this only unqueues locally.
    fun unqueue(id: Long) {
        val sent = pending.value.firstOrNull { it.id == id } ?: return
        pending.value = pending.value.filter { it.id != id }
        val (words, attached) = split(sent.text)
        fill(drafts.putBack(sent.sessionId, words, attached, box()))
    }

    private suspend fun deliver(out: Outgoing, early: Pending?, lane: Lane) {
        val body = out.body
        var session = out.target
        val chosen = out.chosen
        val backend = session?.backend?.ifEmpty { null } ?: chosen?.backend ?: choices().firstOrNull()?.backend ?: "claude"
        val client = client(backend) ?: throw IOException("desktop unreachable")
        val sameBackend = chosen?.backend == backend
        if (session == null) {
            session = client.create(out.folder, chosen?.providerID?.takeIf { sameBackend }, chosen?.modelID?.takeIf { sameBackend }, out.settings.takeIf { backend == "claude" })
            lanes[session.id] = lane
            if (currentFlow.value == null && drafts.shown == NEW_DRAFT) {
                currentFlow.value = session
                newIn.value = null
                loadedFor = session.id
                drafts.rename(NEW_DRAFT, session.id)
            }
            if (!hidden(session.directory)) {
                store.prefs.lastCodeSession = session.id
                store.prefs.lastCodeDir = session.directory
                sessionsFlow.value = listOf(session) + sessionsFlow.value.filter { it.id != session.id }
            }
        }
        val sent = early ?: waiting(session, body)
        val pinned = backend != "claude" && sameBackend
        try {
            lane.changes.withLock { }
            client.prompt(session.id, session.directory, body, chosen?.providerID?.takeIf { pinned }, chosen?.modelID?.takeIf { pinned })
        } catch (err: Exception) {
            pending.value = pending.value.filter { it.id != sent.id }
            throw err
        }
        reconcile()
        tell(session.id, CodeStatus("busy"))
        touch(session.id, System.currentTimeMillis())
        if (session.live != null) syncCurrent()
    }

    fun rename(title: String) = run {
        val session = currentFlow.value ?: return@run
        val name = title.replace(Regex("\\s+"), " ").trim()
        if (name.isEmpty() || name == session.title) return@run
        val client = client(session.backend) ?: throw IOException("desktop unreachable")
        retitle(session.id, name)
        try {
            client.rename(session.id, session.directory, name)
        } catch (err: Exception) {
            retitle(session.id, session.title)
            throw err
        }
    }

    private fun retitle(id: String, title: String) {
        sessionsFlow.value = sessionsFlow.value.map { s -> if (s.id == id) s.copy(title = title).also { it.backend = s.backend } else s }
        currentFlow.value?.takeIf { it.id == id }?.let { s -> currentFlow.value = s.copy(title = title).also { it.backend = s.backend } }
    }

    fun stop() = run {
        val session = currentFlow.value ?: return@run
        client(session.backend)?.abort(session.id, session.directory)
    }

    private val grace = Grace(store.scope)
    val closing: StateFlow<Map<String, Long>> = grace.until
    val closed = MutableStateFlow(0)

    fun closable(session: CodeSession, status: CodeStatus?): Boolean =
        session.backend == "claude" && (session.live != null || status?.type == "busy")

    fun close(session: CodeSession) = grace.start(session.id) {
        run {
            val client = client(session.backend) ?: throw IOException("desktop unreachable")
            client.close(session.id, session.directory)
            forgetLive(session.id)
            closed.value += 1
            refreshListSoon()
        }.join()
    }

    fun undoClose(id: String) = grace.undo(id)

    private fun forgetLive(id: String) {
        tell(id, null)
        sessionsFlow.value = sessionsFlow.value.map { s -> if (s.id == id) s.copy(live = null).also { it.backend = s.backend } else s }
        currentFlow.value?.takeIf { it.id == id }?.let { s -> currentFlow.value = s.copy(live = null).also { it.backend = s.backend } }
    }

    private val replying = HashSet<String>()

    private fun reply(id: String, post: suspend (CodeClient, String) -> Unit) = run {
        val dir = directory ?: return@run
        val client = currentClient() ?: throw IOException("desktop unreachable")
        if (!replying.add(id)) return@run
        try {
            post(client, dir)
        } finally {
            replying.remove(id)
        }
    }

    fun allow(ask: PermissionAsk, response: String) = reply(ask.id) { client, dir ->
        client.permission(ask.sessionID, ask.id, dir, response)
        asksFlow.value = asksFlow.value.filter { it.id != ask.id }
    }

    fun answer(question: QuestionAsk, answers: List<List<String>>) = reply(question.id) { client, dir ->
        client.answer(question.id, dir, answers)
        questionsFlow.value = questionsFlow.value.filter { it.id != question.id }
    }

    fun rejectQuestion(question: QuestionAsk) = reply(question.id) { client, dir ->
        client.reject(question.id, dir)
        questionsFlow.value = questionsFlow.value.filter { it.id != question.id }
    }

    // `then` is a second key for the same question, pressed once the first has landed: typed words go in before the dialog moves on.
    fun press(ask: ScreenAsk, key: String, text: String? = null, then: String? = null) = run {
        val dir = directory ?: return@run
        val client = currentClient() ?: return@run
        if (!replying.add(ask.id)) return@run
        try {
            val landed = pressed(client, ask, dir, key, text)
            val next = if (then != null && landed?.title == ask.title) pressed(client, landed, dir, then, null) else landed
            if (currentFlow.value?.id == ask.sessionID) screensFlow.value = screensFlow.value.filter { it.sessionID != ask.sessionID } + listOfNotNull(next)
        } catch (err: IOException) {
            val fresh = runCatching { client.screens(dir) }.getOrDefault(emptyList()).filter { it.sessionID == ask.sessionID }
            if (currentFlow.value?.id == ask.sessionID) screensFlow.value = fresh
            throw err
        } finally {
            replying.remove(ask.id)
        }
    }

    // The dialog takes no other key while one is on its way, and the session
    // takes no message while the dialog is open, so a key cannot take minutes.
    private suspend fun pressed(client: CodeClient, ask: ScreenAsk, dir: String, key: String, text: String?): ScreenAsk? {
        var landed: ScreenAsk? = null
        kotlinx.coroutines.withTimeoutOrNull(PRESS_PATIENCE_MS) {
            landed = client.press(ask.sessionID, dir, ask.id, key, text)
            true
        } ?: throw IOException("the desktop did not take that key; try again")
        return landed
    }

    // Follows whichever session is open, from one to the next.
    suspend fun watchCurrent() = combine(currentFlow, newIn, modelFlow) { session, folder, chosen ->
        (session?.backend?.ifEmpty { null } ?: chosen?.backend ?: "claude") to (session?.directory ?: folder)
    }.distinctUntilChanged().collectLatest { (backend, dir) -> watch(backend, dir) }

    private suspend fun watch(backend: String, dir: String?) {
        while (currentCoroutineContext().isActive) {
            val client = client(backend)
            if (client == null) {
                liveFlow.value = false
                delay(2_000)
                continue
            }
            try {
                client.events(dir).collect { event ->
                    liveFlow.value = true
                    handle(event)
                }
            } catch (err: Exception) {
                liveFlow.value = false
            }
            liveFlow.value = false
            delay(2_000)
        }
    }

    private fun syncCurrent() {
        if (syncJob?.isActive == true) {
            syncAgain = true
            return
        }
        syncJob = store.scope.launch {
            do {
                syncAgain = false
                delay(250)
                val session = currentFlow.value ?: break
                val client = client(session.backend) ?: break
                if (settingsFor != session.id) fetchSettings(session, client)
                val limit = pageFlow.value
                val list = attempt { client.messages(session.id, session.directory, limit) }.getOrNull() ?: continue
                if (currentFlow.value?.id != session.id) continue
                if (limit < pageFlow.value) {
                    syncAgain = true
                    continue
                }
                shown(session, list, limit)
            } while (syncAgain)
        }
    }

    private fun refreshListSoon() {
        if (listJob?.isActive == true) return
        listJob = store.scope.launch {
            delay(800)
            runCatching { refresh() }
        }
    }

    private fun handle(event: CodeEvent) {
        val p = event.properties
        val sessionID = p["sessionID"]?.jsonPrimitive?.contentOrNull
        val mine = sessionID != null && sessionID == currentFlow.value?.id
        when (event.type) {
            "server.connected" -> {
                if (currentFlow.value != null) {
                    syncCurrent()
                    syncPrompts()
                }
                refreshListSoon()
            }
            "transcript.changed" -> if (sessionID != null) {
                if (mine) syncCurrent()
                val updated = p["updated"]?.jsonPrimitive?.contentOrNull?.toLongOrNull()
                if (updated == null || sessionsFlow.value.none { it.id == sessionID }) refreshListSoon() else touch(sessionID, updated)
            }
            "message.updated" -> if (mine) p["info"]?.let { upsertMessage(json.decodeFromJsonElement<CodeMessage>(it)); reconcile() }
            "message.part.updated" -> if (mine) p["part"]?.let { upsertPart(json.decodeFromJsonElement<CodePart>(it)); reconcile() }
            "message.part.delta" -> if (mine) delta(p)
            "message.removed" -> if (mine) p["messageID"]?.jsonPrimitive?.contentOrNull?.let { id -> entriesFlow.value = entriesFlow.value.filter { it.info.id != id } }
            "message.part.removed" -> if (mine) removePart(p)
            "session.status" -> if (sessionID != null) {
                val status = p["status"]?.let { runCatching { json.decodeFromJsonElement<CodeStatus>(it) }.getOrNull() } ?: CodeStatus()
                if (mine && status.type == "idle") syncCurrent()
                tell(sessionID, status)
            }
            "session.idle" -> if (sessionID != null) {
                if (mine) syncCurrent()
                tell(sessionID, null)
            }
            "session.background" -> if (sessionID != null) background(sessionID, p)
            "session.replaced" -> if (sessionID != null) replacedBy(sessionID, p)
            "session.created", "session.updated" -> p["info"]?.let { info ->
                val told = runCatching { json.decodeFromJsonElement<CodeSession>(info) }.getOrNull() ?: return
                val known = sessionsFlow.value.firstOrNull { it.id == told.id } ?: currentFlow.value?.takeIf { it.id == told.id }
                val session = known?.copy(
                    title = told.title.ifBlank { known.title },
                    directory = told.directory.ifBlank { known.directory },
                    parentID = told.parentID ?: known.parentID,
                    time = CodeTime(known.time.created.takeIf { it > 0 } ?: told.time.created, maxOf(known.time.updated, told.time.updated)),
                ) ?: told
                session.backend = known?.backend?.ifEmpty { null } ?: currentFlow.value?.backend?.ifEmpty { null } ?: modelFlow.value?.backend ?: ""
                if (session.parentID == null && !hidden(session.directory)) sessionsFlow.value = ordered(listOf(session) + sessionsFlow.value.filter { it.id != session.id })
                if (currentFlow.value?.id == session.id) currentFlow.value = session
            }
            "session.deleted" -> if (sessionID != null) {
                sessionsFlow.value = sessionsFlow.value.filter { it.id != sessionID }
                if (currentFlow.value?.id == sessionID) startNew()
            }
            "permission.asked" -> if (mine) runCatching { json.decodeFromJsonElement<PermissionAsk>(p) }.getOrNull()?.let { ask ->
                asksFlow.value = asksFlow.value.filter { it.id != ask.id } + ask
            }
            "permission.replied" -> p["requestID"]?.jsonPrimitive?.contentOrNull?.let { id -> asksFlow.value = asksFlow.value.filter { it.id != id } }
            "question.asked" -> if (mine) runCatching { json.decodeFromJsonElement<QuestionAsk>(p) }.getOrNull()?.let { ask ->
                questionsFlow.value = questionsFlow.value.filter { it.id != ask.id } + ask
            }
            "question.replied", "question.rejected" -> p["requestID"]?.jsonPrimitive?.contentOrNull?.let { id -> questionsFlow.value = questionsFlow.value.filter { it.id != id } }
            "screen.asked" -> if (mine) runCatching { json.decodeFromJsonElement<ScreenAsk>(p) }.getOrNull()?.let { ask ->
                screensFlow.value = screensFlow.value.filter { it.sessionID != ask.sessionID } + ask
            }
            "session.settings" -> if (mine) p["settings"]?.let { raw ->
                val got = runCatching { json.decodeFromJsonElement<SessionSettings>(raw) }.getOrNull() ?: return
                val now = settingsFlow.value
                currentFlow.value?.let { adoptSettings(it, SessionSettings(got.providerID ?: now.providerID, got.modelID ?: now.modelID, got.mode, got.effort)) }
            }
            "screen.cleared" -> p["requestID"]?.jsonPrimitive?.contentOrNull?.let { id -> screensFlow.value = screensFlow.value.filter { it.id != id } }
            "session.error" -> if (sessionID != null) {
                val lost = undelivered(sessionID)
                if (mine || lost) p["error"]?.let { err ->
                    val parsed = runCatching { json.decodeFromJsonElement<MessageError>(err) }.getOrNull()
                    store.report(IllegalStateException(parsed?.text ?: "session error"))
                }
            }
        }
    }

    private fun undelivered(sessionID: String): Boolean {
        val lost = pending.value.filter { it.sessionId == sessionID }
        if (lost.isEmpty()) return false
        pending.value = pending.value - lost.toSet()
        val (words, attached) = split(lost.joinToString("\n\n") { it.text })
        fill(drafts.putBack(sessionID, words, attached, box()))
        return true
    }

    private fun upsertMessage(info: CodeMessage) {
        val list = entriesFlow.value
        val index = list.indexOfFirst { it.info.id == info.id }
        entriesFlow.value = if (index < 0) list + CodeEntry(info) else list.toMutableList().also { it[index] = it[index].copy(info = info) }
    }

    private fun upsertPart(part: CodePart) {
        val list = entriesFlow.value.toMutableList()
        val index = list.indexOfFirst { it.info.id == part.messageID }
        if (index < 0) {
            list.add(CodeEntry(CodeMessage(id = part.messageID, sessionID = part.sessionID, role = "assistant"), listOf(part)))
        } else {
            val parts = list[index].parts.toMutableList()
            val at = parts.indexOfFirst { it.id == part.id }
            if (at < 0) parts.add(part) else parts[at] = part
            list[index] = list[index].copy(parts = parts)
        }
        entriesFlow.value = list
    }

    private fun delta(p: JsonObject) {
        if (p["field"]?.jsonPrimitive?.contentOrNull != "text") return
        val messageID = p["messageID"]?.jsonPrimitive?.contentOrNull ?: return
        val partID = p["partID"]?.jsonPrimitive?.contentOrNull ?: return
        val chunk = p["delta"]?.jsonPrimitive?.contentOrNull ?: return
        val list = entriesFlow.value.toMutableList()
        val index = list.indexOfFirst { it.info.id == messageID }
        if (index < 0) return
        val parts = list[index].parts.toMutableList()
        val at = parts.indexOfFirst { it.id == partID }
        if (at < 0) return
        parts[at] = parts[at].copy(text = (parts[at].text ?: "") + chunk)
        list[index] = list[index].copy(parts = parts)
        entriesFlow.value = list
    }

    private fun removePart(p: JsonObject) {
        val messageID = p["messageID"]?.jsonPrimitive?.contentOrNull ?: return
        val partID = p["partID"]?.jsonPrimitive?.contentOrNull ?: return
        entriesFlow.value = entriesFlow.value.map { entry ->
            if (entry.info.id == messageID) entry.copy(parts = entry.parts.filter { it.id != partID }) else entry
        }
    }
}
