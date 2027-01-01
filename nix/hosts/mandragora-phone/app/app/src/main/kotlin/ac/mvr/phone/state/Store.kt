package ac.mvr.phone.state

import android.app.Application
import android.content.Intent
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities
import android.net.NetworkRequest
import android.content.ComponentName
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.net.Uri
import android.os.PowerManager
import android.os.SystemClock
import ac.mvr.phone.BuildConfig
import ac.mvr.phone.media.MIRROR_BUDGET_MS
import ac.mvr.phone.media.MusicMirrorJob
import ac.mvr.phone.media.PhoneMediaJob
import ac.mvr.phone.net.PhoneMediaApi
import ac.mvr.phone.net.BridgeClient
import ac.mvr.phone.net.BridgeConfig
import ac.mvr.phone.net.DesktopMedia
import ac.mvr.phone.net.Http
import ac.mvr.phone.net.Lease
import ac.mvr.phone.logic.HEARTBEAT_MS
import ac.mvr.phone.logic.configWaitMs
import ac.mvr.phone.logic.heldElsewhere
import ac.mvr.phone.logic.mediaPolls
import ac.mvr.phone.logic.mediaWaitMs
import ac.mvr.phone.logic.mpdIdleSeconds
import ac.mvr.phone.logic.resumes
import ac.mvr.phone.net.Lyrics
import ac.mvr.phone.net.MediaState
import ac.mvr.phone.net.MpdClient
import ac.mvr.phone.net.MpdSnapshot
import ac.mvr.phone.net.MpdSong
import ac.mvr.phone.net.Palette
import ac.mvr.phone.net.Ports
import ac.mvr.phone.net.ThemeClient
import ac.mvr.phone.net.Unreachable
import ac.mvr.phone.net.VolumeState
import ac.mvr.phone.net.json
import ac.mvr.phone.play.Artwork
import ac.mvr.phone.play.LocalLibrary
import ac.mvr.phone.play.LocalTrack
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.distinctUntilChanged
import kotlinx.coroutines.flow.map
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import kotlinx.serialization.encodeToString
import java.io.File

interface PlayerHost {
    fun useRemote()
    fun useLocal(uri: Uri, title: String, artist: String?, positionMs: Long, play: Boolean)
    fun localArtwork(uri: Uri, artwork: ByteArray)
    fun localPositionMs(): Long
    fun localDurationMs(): Long
    fun localIsPlaying(): Boolean
    fun localPlay()
    fun localPause()
    fun localSeek(positionMs: Long)
    fun localHasMedia(): Boolean
}

data class NowState(
    val owner: String = "desk",
    val file: String? = null,
    val title: String = "nothing playing",
    val artist: String? = null,
    val elapsed: Double = 0.0,
    val duration: Double = 0.0,
    val playing: Boolean = false,
    val next: String? = null,
) {
    val phoneOwns: Boolean get() = owner == "phone"
}

private data class PhoneSide(val queue: List<MpdSong>, val index: Int, val playing: Boolean, val positionMs: Long, val durationMs: Long)

private const val TAILSCALE = "com.tailscale.ipn"
private const val LYRICS_RETRIES = 6
private const val LYRICS_RETRY_MS = 2_000L
private const val LOCAL_FAILURE_LIMIT = 5

class Store(private val app: Application, val desktopIp: String = BuildConfig.DESKTOP_IP) {
    val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    val appContext: Application get() = app
    val library = LocalLibrary(app)
    val prefs = Prefs(app)
    val requestedScreen = MutableStateFlow<String?>(null)

    val config = MutableStateFlow(prefs.desktop?.let { runCatching { json.decodeFromString<BridgeConfig>(it) }.getOrNull() })
    private fun port(get: (Ports) -> Int, fallback: Int): Int = config.value?.ports?.let(get) ?: fallback
    fun desktopUrl(get: (Ports) -> Int, fallback: Int): String = "http://$desktopIp:${port(get, fallback)}"
    val bridgeUrl: String get() = desktopUrl({ it.bridge }, BuildConfig.BRIDGE_PORT)

    val bridge = BridgeClient({ bridgeUrl }, { prefs.deviceId })
    val mpd = MpdClient({ desktopIp }, { port({ it.mpd }, 6600) })
    val theme = ThemeClient { "http://$desktopIp:${port({ it.theme }, 6684)}" }
    val money = MoneyStore(this)
    val hub = HubStore(this)
    val update = UpdateStore(this, app)
    val load = LoadStore(this)
    val gpu = GpuStore(this)
    val metrics = MetricsStore(this)
    val power = PowerStore(this)
    val bluetooth = BluetoothStore(this)
    val mic = MicStore(this)
    val clipboard = ClipboardStore(this)
    val find = FindStore(this)
    val code = CodeStore(this)
    val dictation = Dictation(
        scope, File(app.filesDir, "said.m4a"),
        transcribe = { bridge.transcribe(it).text.trim() }, deliver = { into, text -> code.dictated(into, text) }, report = { report(code.humanize(it)) },
    )
    val talk = TalkStore(this)
    val photos = PhoneMediaStore(app, PhoneMediaApi { "http://$desktopIp:${port({ it.bridge }, BuildConfig.BRIDGE_PORT)}" })
    val music = MusicMirrorStore(app, bridge) { photos.refreshAllowed() }
    val inbox = InboxStore(this)
    val mail = MailStore(this)
    val voice = VoiceStore(this)
    val watch = WatchStore(this)
    val alarm = AlarmStore(this)
    val viewer = ViewerStore(this)
    val share = ShareStore(this)
    val files = FilesStore(this)
    val ask = AskStore(this)
    val plugin = PluginStore(this)
    val launch = LaunchStore(this)
    val audit = AuditStore(this, app)
    val adb = AdbStore(this, app)

    val reachable = MutableStateFlow(false)
    val checking = MutableStateFlow(true)
    val vpnOff = MutableStateFlow(false)
    private val recheck = MutableSharedFlow<Unit>(extraBufferCapacity = 1)
    val mpdReachable = MutableStateFlow(false)
    val mpdSnapshot = MutableStateFlow<MpdSnapshot?>(null)
    private var snapshotAtMs = 0L
    val lease = MutableStateFlow(Lease())
    val volume = MutableStateFlow(VolumeState())
    val lyrics = MutableStateFlow<Lyrics?>(null)
    val lyricsFile = MutableStateFlow<String?>(null)
    val lyricsBusy = MutableStateFlow(false)
    val palette = MutableStateFlow(Palette())
    val localPlaying = MutableStateFlow(false)
    val localPositionMs = MutableStateFlow(0L)
    val localDurationMs = MutableStateFlow(0L)
    val phoneQueue = MutableStateFlow<List<MpdSong>>(emptyList())
    val phoneIndex = MutableStateFlow(-1)
    val localNames = MutableStateFlow<Set<String>>(emptySet())
    val localSongs = MutableStateFlow<List<MpdSong>>(emptyList())
    val notice = MutableStateFlow<String?>(null)
    val cover = MutableStateFlow<Bitmap?>(null)
    val coverSettled = MutableStateFlow(false)
    val media = MutableStateFlow<List<DesktopMedia>>(emptyList())
    private var mediaAtMs = 0L
    private val mediaPoke = MutableSharedFlow<Unit>(extraBufferCapacity = 1)
    private var coverKey: String? = null
    private var noticeJob: Job? = null
    val foreground = MutableStateFlow(false)
    val busy = MutableStateFlow(false)
    private val tick = MutableStateFlow(0L)
    private val handoff = Mutex()
    private var heartbeatJob: Job? = null
    private var volumeTarget: Int? = null
    private var volumeJob: Job? = null
    private var lyricsRequest = 0
    private var artworkJob: Job? = null
    private var localFailures = 0

    var host: PlayerHost? = null
        set(value) {
            field = value
            if (value != null && lease.value.owner == "phone" && !busy.value && !value.localHasMedia()) restoreLocal(lease.value)
        }

    fun remoteElapsedMs(): Long {
        val snap = mpdSnapshot.value ?: return 0L
        val base = (snap.status.elapsed * 1000).toLong()
        return if (snap.status.playing) base + (SystemClock.elapsedRealtime() - snapshotAtMs) else base
    }

    private val phoneSide = combine(phoneQueue, phoneIndex, localPlaying, localPositionMs, localDurationMs) { queue, index, playing, position, duration ->
        PhoneSide(queue, index, playing, position, duration)
    }

    val now: StateFlow<NowState> = combine(mpdSnapshot, lease, phoneSide, tick) { snap, lease, phone, _ ->
        if (lease.owner == "phone") {
            val song = phone.queue.getOrNull(phone.index)
            val file = song?.file ?: lease.file
            NowState(
                owner = "phone",
                file = file,
                title = song?.name ?: lease.title ?: file?.substringAfterLast('/')?.substringBeforeLast('.') ?: "nothing playing",
                artist = song?.artist ?: lease.artist,
                elapsed = phone.positionMs / 1000.0,
                duration = phone.durationMs.takeIf { it > 0 }?.let { it / 1000.0 } ?: song?.duration ?: lease.duration ?: 0.0,
                playing = phone.playing,
                next = phoneNext(phone.queue, phone.index)?.name,
            )
        } else {
            val status = snap?.status
            val song = snap?.song
            NowState(
                owner = "desk",
                file = song?.file,
                title = song?.name ?: "nothing playing",
                artist = song?.artist,
                elapsed = remoteElapsedMs() / 1000.0,
                duration = status?.duration ?: song?.duration ?: 0.0,
                playing = status?.playing ?: false,
                next = snap?.next?.name,
            )
        }
    }.stateIn(scope, SharingStarted.Eagerly, NowState())

    private fun phoneNext(queue: List<MpdSong>, index: Int): MpdSong? {
        if (queue.isEmpty() || index < 0) return null
        return queue.getOrNull(index + 1) ?: if (repeatOn()) queue.first() else null
    }

    val localRepeat = MutableStateFlow<String?>(null)

    val repeatMode: StateFlow<String> = combine(mpdSnapshot, localRepeat) { snap, local ->
        local ?: when {
            snap?.status?.single == true && snap.status.repeat -> "one"
            snap?.status?.repeat == true -> "all"
            else -> "off"
        }
    }.stateIn(scope, SharingStarted.Eagerly, "off")

    private fun repeatOn(): Boolean = repeatMode.value != "off"

    private fun singleOn(): Boolean = repeatMode.value == "one"

    fun cycleRepeat() = act {
        localRepeat.value = when (repeatMode.value) {
            "off" -> "all"
            "all" -> "one"
            else -> "off"
        }
        if (mpdReachable.value) {
            try { refreshMpd() } catch (err: Unreachable) { mpdReachable.value = false }
        }
    }

    private suspend fun pushRepeat(pending: String) {
        try {
            mpd.setFlag("repeat", pending != "off")
            mpd.setFlag("single", pending == "one")
        } catch (err: Unreachable) {
            throw err
        } catch (err: Exception) {
            report(err)
        }
    }

    private fun nowSong(): MpdSong? = phoneQueue.value.getOrNull(phoneIndex.value)
        ?: lease.value.let { current -> current.file?.let { MpdSong(it, current.artist, current.title, null, current.duration) } }

    private fun nowFile(): String? = nowSong()?.file

    fun start() {
        scope.launch {
            combine(foreground, lease) { fg, current -> fg || current.owner == "phone" }.distinctUntilChanged().collectLatest { ticking ->
                while (ticking) {
                    tick.value = SystemClock.elapsedRealtime()
                    delay(500)
                }
            }
        }
        scope.launch { loopConfig() }
        scope.launch { adb.ensure() }
        watchVpn()
        scope.launch {
            foreground.collect { fg ->
                if (fg) {
                    if (!reachable.value) checking.value = true
                    recheck.tryEmit(Unit)
                    mpd.wake()
                }
            }
        }
        scope.launch { loopMpd() }
        scope.launch { loopWhileForeground(15_000) { refreshVolume() } }
        scope.launch { loopWhileForeground(10_000) { refreshLease() } }
        scope.launch { loopWhileForeground(5_000) { refreshPalette() } }
        scope.launch { loopWhileForeground(60_000) { refreshLocalNames() } }
        scope.launch { loopWhileForeground(60_000) { money.refresh() } }
        scope.launch { loopWhileForeground(30_000) { hub.refresh() } }
        scope.launch { loopWhileForeground(300_000) { update.refresh() } }
        scope.launch { loopWhileForeground(10_000) { load.refresh() } }
        scope.launch { loopWhileForeground(10_000) { gpu.refresh() } }
        scope.launch { loopWhileForeground(30_000) { metrics.refresh() } }
        scope.launch { loopWhileForeground(60_000) { audit.refresh() } }
        scope.launch { loopWhileForeground(30_000) { power.refresh() } }
        scope.launch { loopWhileForeground(10_000) { bluetooth.refresh() } }
        scope.launch { loopClipboardMirror() }
        scope.launch { loopWhileForeground(5_000) { code.refresh() } }
        scope.launch { loopWhileForeground(10_000) { if (photos.refreshAllowed()) PhoneMediaJob.schedule(app).also { photos.sync() } } }
        scope.launch { loopWhileForeground(15 * 60_000) { syncMusic() } }
        scope.launch { foreground.collectLatest { fg -> if (fg) code.watchList() } }
        scope.launch { loopMedia() }
        scope.launch { inbox.listen() }
        scope.launch { alarm.follow() }
        scope.launch { alarm.sound() }
        scope.launch { loopWhileForeground(60_000) { mail.load() } }
        scope.launch { loopWhileForeground(30_000) { voice.refresh() } }
        scope.launch { loopWhileForeground(30_000) { watch.refresh() } }
        scope.launch { loopWhileForeground(60_000) { share.refresh() } }
        scope.launch { loopWhileForeground(30_000) { ask.refresh() } }
        scope.launch { loopWhileForeground(30_000) { plugin.refresh() } }
        scope.launch { loopWhileForeground(30_000) { launch.refresh() } }
        scope.launch { loopWhileForeground(30_000) { clipboard.refresh() } }
        scope.launch {
            lease.map { it.owner == "phone" }.distinctUntilChanged().collectLatest { mine ->
                while (mine) {
                    host?.let { h ->
                        localPositionMs.value = h.localPositionMs()
                        localDurationMs.value = h.localDurationMs()
                    }
                    delay(500)
                }
            }
        }
        scope.launch {
            combine(foreground, reachable) { fg, ok -> fg && ok }.collect { live -> if (live) refreshAll() }
        }
        scope.launch {
            now.map { it.owner to it.file }.distinctUntilChanged().collectLatest { (owner, file) -> loadCover(owner, file) }
        }
        scope.launch {
            var previous = lease.value.owner
            lease.collect { current ->
                if (current.owner == "phone" && heartbeatJob?.isActive != true) heartbeatJob = launch { loopHeartbeat() }
                if (current.owner != "phone") { heartbeatJob?.cancel(); heartbeatJob = null }
                val h = host
                if (h != null && !busy.value) {
                    if (previous == "phone" && current.owner == "desk") {
                        h.localPause()
                        h.useRemote()
                        phoneQueue.value = emptyList()
                        phoneIndex.value = -1
                    }
                    if (current.owner == "phone" && !h.localHasMedia()) restoreLocal(current)
                }
                if (previous == "phone" && current.owner == "desk" && !busy.value) {
                    mpdSnapshot.value?.song?.file?.let { if (it != lyricsFile.value) loadLyrics(it) }
                }
                previous = current.owner
            }
        }
    }

    private suspend fun syncMusic() {
        if (!photos.refreshAllowed()) return
        MusicMirrorJob.schedule(app)
        music.sync(System.currentTimeMillis() + MIRROR_BUDGET_MS)
    }

    private suspend fun loopWhileForeground(intervalMs: Long, block: suspend () -> Unit) {
        while (scope.isActive) {
            if (foreground.value) runCatching { block() }
            delay(intervalMs)
        }
    }

    private suspend fun loopClipboardMirror() {
        while (scope.isActive) {
            if (foreground.value && prefs.clipboardMirror.value && reachable.value) {
                runCatching { clipboard.mirrorTick() }
            }
            delay(2_000)
        }
    }

    fun vpnActive(): Boolean {
        val cm = app.getSystemService(ConnectivityManager::class.java) ?: return true
        return runCatching { cm.allNetworks.any { cm.getNetworkCapabilities(it)?.hasTransport(NetworkCapabilities.TRANSPORT_VPN) == true } }.getOrDefault(true)
    }

    private fun watchVpn() {
        val cm = app.getSystemService(ConnectivityManager::class.java) ?: return
        val request = NetworkRequest.Builder()
            .addTransportType(NetworkCapabilities.TRANSPORT_VPN)
            .removeCapability(NetworkCapabilities.NET_CAPABILITY_NOT_VPN)
            .build()
        runCatching {
            cm.registerNetworkCallback(request, object : ConnectivityManager.NetworkCallback() {
                override fun onAvailable(network: Network) {
                    vpnOff.value = false
                    recheck.tryEmit(Unit)
                }

                override fun onLost(network: Network) {
                    recheck.tryEmit(Unit)
                }
            })
        }
    }

    fun openTailscale() {
        runCatching { app.sendBroadcast(Intent("com.tailscale.ipn.CONNECT_VPN").setClassName(TAILSCALE, "$TAILSCALE.IPNReceiver")) }
        app.packageManager.getLaunchIntentForPackage(TAILSCALE)?.let { runCatching { app.startActivity(it.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) } }
        recheck.tryEmit(Unit)
    }

    fun learn(told: BridgeConfig) {
        config.value = told
        prefs.desktop = json.encodeToString(told.copy(time = 0.0))
    }

    private suspend fun loopConfig() {
        var misses = 0
        while (scope.isActive) {
            val ok = runCatching { learn(bridge.config()) }.isSuccess
            reachable.value = ok
            vpnOff.value = !ok && !vpnActive()
            misses = if (ok) 0 else misses + 1
            checking.value = !ok && misses < 3 && !vpnOff.value
            withTimeoutOrNull(configWaitMs(ok, misses, foreground.value)) { recheck.first() }
        }
    }

    private suspend fun loopMpd() {
        while (scope.isActive) {
            try {
                refreshMpd()
                mpd.idle(mpdIdleSeconds(foreground.value))
            } catch (err: Exception) {
                mpdReachable.value = false
                delay(5_000)
            }
        }
    }

    private suspend fun loopMedia() {
        var misses = 0
        while (scope.isActive) {
            val polls = mediaPolls(foreground.value, host != null, screenOn())
            if (polls) {
                val ok = runCatching { refreshMedia() }.isSuccess
                misses = if (ok) 0 else misses + 1
                if (misses >= 3 && media.value.isNotEmpty()) media.value = emptyList()
            }
            withTimeoutOrNull(mediaWaitMs(foreground.value, polls)) { mediaPoke.first() }
        }
    }

    private fun screenOn(): Boolean = app.getSystemService(PowerManager::class.java)?.isInteractive ?: true

    private suspend fun loopHeartbeat() {
        while (scope.isActive && lease.value.owner == "phone") {
            val h = host
            if (h != null && !busy.value) runCatching {
                adopt(bridge.heartbeat(nowSong(), phonePositionMs(h) / 1000.0, h.localIsPlaying()))
            }
            delay(HEARTBEAT_MS)
        }
    }

    private suspend fun adopt(remote: Lease) {
        if (busy.value) return
        if (heldElsewhere(remote, prefs.deviceId)) {
            lease.value = remote.copy(owner = "desk")
            return
        }
        val h = host
        val lapsed = remote.owner == "desk" && lease.value.owner == "phone" && !remote.playing && h != null && h.localHasMedia()
        lease.value = if (lapsed) bridge.takeLease("phone", nowFile(), h!!.localPositionMs() / 1000.0, h.localIsPlaying()) else remote
    }

    private fun phonePositionMs(h: PlayerHost): Long = if (h.localHasMedia()) h.localPositionMs() else (lease.value.elapsed * 1000).toLong()

    suspend fun refreshMpd() {
        val pending = localRepeat.value
        if (pending != null) pushRepeat(pending)
        val snap = mpd.snapshot()
        snapshotAtMs = SystemClock.elapsedRealtime()
        mpdSnapshot.value = snap
        mpdReachable.value = true
        if (pending != null && localRepeat.value == pending) localRepeat.value = null
        val file = snap.song?.file
        if (lease.value.owner == "desk" && file != null && file != lyricsFile.value) loadLyrics(file)
        if (lease.value.owner == "phone" && snap.status.playing && !busy.value) scope.launch { refreshLease() }
    }

    private fun refreshAll() = scope.launch {
        runCatching { refreshVolume() }
        runCatching { refreshLease() }
        runCatching { refreshPalette() }
        runCatching { refreshLocalNames() }
        runCatching { money.refresh() }
        runCatching { hub.refresh() }
        runCatching { update.refresh() }
        runCatching { load.refresh() }
        runCatching { gpu.refresh() }
        runCatching { metrics.refresh() }
        runCatching { audit.refresh() }
        runCatching { power.refresh() }
        runCatching { refreshMedia() }
        runCatching { voice.refresh() }
        val file = now.value.file
        if (file != null && file != lyricsFile.value && !lyricsBusy.value) loadLyrics(file)
    }

    suspend fun refreshVolume() { runCatching { volume.value = bridge.volume() } }
    suspend fun refreshMedia() = adoptMedia(bridge.media())
    fun toggleMedia(player: String) = act { deskCommand(player, "play-pause") }
    fun pokeMedia() { mediaPoke.tryEmit(Unit) }

    private fun adoptMedia(state: MediaState) {
        mediaAtMs = SystemClock.elapsedRealtime()
        media.value = state.players
    }

    fun mediaPositionMs(player: DesktopMedia): Long =
        (player.position * 1000).toLong() + if (player.playing) SystemClock.elapsedRealtime() - mediaAtMs else 0L

    suspend fun deskCommand(player: String, action: String, position: Double? = null) {
        if (resumes(action, player, media.value)) runCatching { pauseMusic() }
        adoptMedia(bridge.mediaAction(player, action, position))
    }

    private suspend fun pauseMusic() {
        if (lease.value.owner == "phone") {
            host?.localPause()
        } else if (mpdSnapshot.value?.status?.playing == true) {
            mpd.pause(true)
            refreshMpd()
        }
    }

    fun yieldDesk() {
        val playing = media.value.filter { it.playing }
        if (playing.isEmpty()) return
        scope.launch {
            playing.forEach { runCatching { adoptMedia(bridge.mediaAction(it.player, "pause")) } }
        }
    }
    suspend fun refreshLease() { runCatching { adopt(bridge.lease()) } }
    suspend fun refreshPalette() { runCatching { palette.value = theme.palette() } }

    suspend fun refreshLocalNames(): Set<String> {
        val names = runCatching { library.names() }.getOrDefault(localNames.value)
        localNames.value = names
        return names
    }

    fun refreshLocalNamesAsync() = scope.launch { refreshLocalNames() }

    suspend fun refreshLocalSongs(): List<MpdSong> {
        val songs = runCatching { library.tracks() }.getOrDefault(localSongs.value)
        localSongs.value = songs
        return songs
    }

    fun applyIconBucket() {
        val hsv = FloatArray(3)
        runCatching { android.graphics.Color.colorToHSV(android.graphics.Color.parseColor(palette.value.primary), hsv) }.getOrElse { return }
        val bucket = ((Math.round(hsv[0] / 30f) % 12) + 12) % 12
        val current = prefs.iconBucket
        if (bucket == current) return
        val pm = app.packageManager
        runCatching {
            pm.setComponentEnabledSetting(ComponentName(app, "ac.mvr.phone.Icon$bucket"), PackageManager.COMPONENT_ENABLED_STATE_ENABLED, PackageManager.DONT_KILL_APP)
            pm.setComponentEnabledSetting(ComponentName(app, "ac.mvr.phone.Icon$current"), PackageManager.COMPONENT_ENABLED_STATE_DISABLED, PackageManager.DONT_KILL_APP)
            prefs.iconBucket = bucket
        }
    }

    fun report(err: Throwable) {
        if (err is CancellationException) return
        val text = when (err) {
            is Unreachable -> "desktop unreachable"
            else -> err.message ?: err.toString()
        }
        noticeJob?.cancel()
        notice.value = text
        noticeJob = scope.launch {
            delay(5_000)
            notice.value = null
        }
    }

    private suspend fun loadCover(owner: String, file: String?) {
        val key = "$owner:$file"
        if (key == coverKey && cover.value != null) return
        coverKey = key
        cover.value = null
        coverSettled.value = false
        try {
            if (file == null) return
            val bytes = runCatching {
                if (owner == "phone") library.find(file)?.let { library.artwork(it.uri) } ?: bridge.cover(file) else bridge.cover(file)
            }.getOrNull() ?: return
            val bitmap = withContext(Dispatchers.IO) { Artwork.decode(bytes) } ?: return
            if (coverKey == key) cover.value = bitmap
        } finally {
            if (coverKey == key) coverSettled.value = true
        }
    }

    private data class Source(val uri: Uri, val name: String, val local: Boolean)

    private suspend fun sourceFor(file: String): Source? {
        runCatching { library.find(file) }.getOrNull()?.let { return Source(it.uri, it.displayName, true) }
        if (!reachable.value) return null
        return Source(Uri.parse(bridge.fileUrl(file)), file.substringAfterLast('/'), false)
    }

    private suspend fun artworkFor(source: Source, file: String): ByteArray? =
        if (source.local) library.artwork(source.uri)
        else runCatching { bridge.cover(file)?.let { withContext(Dispatchers.Default) { Artwork.shrink(it) } } }.getOrNull()

    private fun attachArtwork(h: PlayerHost, source: Source, file: String) {
        artworkJob?.cancel()
        artworkJob = scope.launch {
            val artwork = artworkFor(source, file) ?: return@launch
            h.localArtwork(source.uri, artwork)
        }
    }

    private fun playLocal(h: PlayerHost, track: Source, file: String, title: String, artist: String?, positionMs: Long, play: Boolean) {
        h.useLocal(track.uri, title, artist, positionMs, play)
        attachArtwork(h, track, file)
    }

    private fun missing(name: String) = IllegalStateException("not on the phone and the desktop is unreachable · $name")

    private fun restoreLocal(current: Lease) = scope.launch {
        val file = current.file ?: return@launch
        val track = sourceFor(file) ?: return@launch
        val h = host ?: return@launch
        if (lease.value.owner != "phone" || lease.value.file != file || busy.value || h.localHasMedia()) return@launch
        val seed = listOf(MpdSong(file, current.artist, current.title, null, current.duration))
        val fresh = phoneQueue.value.isEmpty()
        if (fresh) {
            phoneQueue.value = seed
            phoneIndex.value = 0
        }
        playLocal(h, track, file, current.title ?: track.name, current.artist, (current.elapsed * 1000).toLong(), false)
        if (fresh) {
            if (mpdSnapshot.value == null) runCatching { refreshMpd() }
            extendQueue(seed, file)
        }
    }

    fun act(block: suspend () -> Unit): Job = scope.launch {
        try { block() } catch (err: Exception) { report(err) }
    }

    fun togglePlay() = act {
        val h = host
        if (now.value.phoneOwns && h != null) {
            if (!h.localHasMedia()) restoreLocal(lease.value).join()
            if (h.localIsPlaying()) h.localPause() else { yieldDesk(); h.localPlay() }
        } else {
            val status = mpdSnapshot.value?.status
            when {
                status?.playing == true -> mpd.pause(true)
                status?.state == "pause" -> { yieldDesk(); mpd.pause(false) }
                else -> { yieldDesk(); mpd.play() }
            }
            refreshMpd()
        }
    }

    fun next() = act { skip(1) }

    fun previous() = act { skip(-1) }

    private suspend fun skip(step: Int) {
        if (now.value.phoneOwns) {
            localAdvance(step, host?.localIsPlaying() == true || prefs.autoplaySkip.value)
            return
        }
        skipDesk(step)
        refreshMpd()
    }

    suspend fun skipDesk(step: Int) {
        val status = mpd.snapshot().status
        val move = if (step > 0) "next" else "previous"
        val start = when {
            status.state != "stop" -> listOf(move)
            status.song == null -> listOf("play")
            step > 0 -> listOf("play ${status.nextSong ?: return}")
            else -> listOf("play", move)
        }
        val settle = when {
            status.playing -> null
            !prefs.autoplaySkip.value -> "pause 1"
            status.state == "pause" -> "play"
            else -> null
        }
        mpd.commandList(start + listOfNotNull(settle))
    }

    fun seek(seconds: Double) = act {
        val h = host
        if (now.value.phoneOwns && h != null) h.localSeek((seconds * 1000).toLong())
        else { mpd.seek(seconds); refreshMpd() }
    }

    suspend fun setSinkVolume(level: Int) { volume.value = bridge.setVolume(level = level.coerceIn(0, 100)) }
    suspend fun setSinkMuted(muted: Boolean) { volume.value = bridge.setVolume(muted = muted) }
    suspend fun stepSinkVolume(step: Int) { volume.value = bridge.stepVolume(step) }
    fun setSinkMutedAsync(muted: Boolean) = act { setSinkMuted(muted) }
    fun stepSinkVolumeAsync(step: Int) = act { stepSinkVolume(step) }

    fun dragSinkVolume(level: Int) {
        volumeTarget = level
        if (volumeJob?.isActive == true) return
        volumeJob = scope.launch {
            while (true) {
                val target = volumeTarget ?: break
                volumeTarget = null
                try { setSinkVolume(target) } catch (err: Exception) { report(err); break }
                delay(120)
            }
        }
    }

    fun retag(field: String, value: String) = act {
        val current = now.value
        val file = current.file ?: return@act
        val v = value.trim()
        if (v.isEmpty()) return@act
        bridge.retag(file, field, v)
        if (current.owner == "phone") patchPhoneTag(file, field, v)
        else {
            patchSnapshotTag(file, field, v)
            refreshMpd()
        }
    }

    private fun patchPhoneTag(file: String, field: String, value: String) {
        phoneQueue.value = phoneQueue.value.map { song ->
            if (song.file != file) song else if (field == "title") song.copy(title = value) else song.copy(artist = value)
        }
        val cur = lease.value
        if (cur.owner == "phone" && cur.file == file) {
            lease.value = if (field == "title") cur.copy(title = value) else cur.copy(artist = value)
        }
    }

    private fun patchSnapshotTag(file: String, field: String, value: String) {
        val snap = mpdSnapshot.value ?: return
        val song = snap.song
        if (song == null || song.file != file) return
        val updated = if (field == "title") song.copy(title = value) else song.copy(artist = value)
        mpdSnapshot.value = MpdSnapshot(snap.status, updated, snap.next)
    }

    fun takeOver(target: String) = act {
        handoff.withLock {
            busy.value = true
            try {
                val h = host ?: throw IllegalStateException("player not ready yet")
                if (target == "phone") moveToPhone(h) else moveToDesk(h)
            } finally {
                busy.value = false
            }
        }
    }

    private suspend fun moveToPhone(h: PlayerHost) {
        val online = reachable.value
        if (online) runCatching { refreshMpd() }
        val snap = mpdSnapshot.value
        val expected = snap?.song?.file
        if (online && snap != null && expected == null) throw IllegalStateException("desktop has nothing to hand over")
        val known = expected?.let { sourceFor(it) ?: throw missing(it.substringAfterLast('/')) }
        val granted = if (online) bridge.takeLease("phone", null, null, null) else {
            runCatching { if (snap?.status?.playing == true) mpd.pause(true) }
            Lease(
                owner = "phone",
                file = snap?.song?.file,
                elapsed = remoteElapsedMs() / 1000.0,
                playing = snap?.status?.playing ?: false,
                artist = snap?.song?.artist,
                title = snap?.song?.title,
                duration = snap?.status?.duration ?: snap?.song?.duration,
            )
        }
        val file = granted.file ?: throw IllegalStateException("desktop has nothing to hand over")
        val track = if (file == expected) known else sourceFor(file)
        if (track == null) {
            if (online) bridge.takeLease("desk", granted.file, granted.elapsed, granted.playing)
            throw missing(file.substringAfterLast('/'))
        }
        val current = MpdSong(file, granted.artist, granted.title, null, granted.duration)
        val seed = listOf(current)
        phoneQueue.value = seed
        phoneIndex.value = 0
        lease.value = granted
        playLocal(h, track, file, granted.title ?: track.name, granted.artist, (granted.elapsed * 1000).toLong(), granted.playing)
        loadLyrics(file)
        extendQueue(seed, file, snap)
    }

    private suspend fun extendQueue(seed: List<MpdSong>, file: String, snap: MpdSnapshot? = mpdSnapshot.value) {
        val names = refreshLocalNames()
        val copied = runCatching { copyQueue(snap, file, names) }.getOrDefault(emptyList())
        if (phoneQueue.value !== seed || phoneIndex.value != 0) return
        val queue = if (copied.any { it.file == file }) copied else seed + copied
        val at = queue.indexOfFirst { it.file == file && it.pos == snap?.status?.song }
        phoneQueue.value = queue
        phoneIndex.value = if (at >= 0) at else queue.indexOfFirst { it.file == file }
    }

    private suspend fun copyQueue(snap: MpdSnapshot?, file: String, names: Set<String>): List<MpdSong> {
        val status = snap?.status ?: return emptyList()
        val online = reachable.value
        val local = mpd.queueWindow(0, status.playlistLength).filter { online || it.file.substringAfterLast('/') in names }
        if (!status.random) return local
        return listOfNotNull(local.firstOrNull { it.file == file }) + local.filter { it.file != file }.shuffled()
    }

    private suspend fun moveToDesk(h: PlayerHost) {
        if (!reachable.value) throw Unreachable("desktop unreachable")
        val positionMs = phonePositionMs(h)
        val playing = h.localIsPlaying()
        h.localPause()
        val granted = try {
            bridge.takeLease("desk", nowFile(), positionMs / 1000.0, playing)
        } catch (err: Exception) {
            if (playing) h.localPlay()
            throw err
        }
        lease.value = granted
        phoneQueue.value = emptyList()
        phoneIndex.value = -1
        h.useRemote()
        refreshMpd()
    }

    private suspend fun startLocal(h: PlayerHost, song: MpdSong, track: Source, positionMs: Long, play: Boolean) {
        lease.value = lease.value.copy(file = song.file, title = song.title, artist = song.artist, duration = song.duration, elapsed = positionMs / 1000.0)
        playLocal(h, track, song.file, song.name, song.artist, positionMs, play)
        runCatching { bridge.heartbeat(song, positionMs / 1000.0, play) }
        loadLyrics(song.file)
    }

    private suspend fun localAdvance(step: Int, play: Boolean): Boolean {
        val h = host ?: return false
        val queue = phoneQueue.value
        if (queue.isEmpty()) return false
        var index = phoneIndex.value
        val skipped = ArrayList<MpdSong>()
        for (attempt in queue.indices) {
            index += step
            if (index !in queue.indices) {
                if (!repeatOn()) break
                index = (index + queue.size) % queue.size
            }
            val song = queue[index]
            val track = sourceFor(song.file)
            if (track == null) {
                skipped.add(song)
                continue
            }
            phoneIndex.value = index
            startLocal(h, song, track, 0, play)
            if (skipped.isNotEmpty()) report(missingAll(skipped))
            return true
        }
        if (skipped.isNotEmpty()) throw missingAll(skipped)
        return false
    }

    private fun missingAll(songs: List<MpdSong>) =
        missing(if (songs.size == 1) songs.first().name else "${songs.first().name} and ${songs.size - 1} more")

    fun localStarted() {
        localFailures = 0
    }

    fun localFailed(reason: String, playing: Boolean) = act {
        recheck.tryEmit(Unit)
        val h = host ?: return@act
        if (!now.value.phoneOwns || busy.value) return@act
        val name = nowSong()?.name ?: "this song"
        localFailures++
        val advanced = playing &&
            localFailures < phoneQueue.value.size.coerceAtMost(LOCAL_FAILURE_LIMIT) &&
            runCatching { localAdvance(1, true) }.getOrDefault(false)
        if (!advanced) {
            h.localPause()
            localFailures = 0
        }
        report(IllegalStateException("${if (advanced) "skipped" else "can't play"} $name · $reason"))
    }

    fun localEnded() = act {
        if (singleOn()) {
            host?.let { it.localSeek(0); it.localPlay() }
            return@act
        }
        localAdvance(1, true)
    }

    fun playSong(song: MpdSong) = act {
        yieldDesk()
        val h = host
        if (h != null && (now.value.phoneOwns || !reachable.value)) {
            val track = sourceFor(song.file) ?: throw missing(song.name)
            if (now.value.phoneOwns) {
                val queue = phoneQueue.value.toMutableList()
                val at = (phoneIndex.value + 1).coerceIn(0, queue.size)
                queue.add(at, song)
                phoneQueue.value = queue
                phoneIndex.value = at
            } else {
                phoneQueue.value = listOf(song)
                phoneIndex.value = 0
                lease.value = lease.value.copy(owner = "phone")
            }
            startLocal(h, song, track, 0, true)
        } else {
            val id = mpd.addId(song.file, afterCurrent = mpdSnapshot.value?.status?.song != null)
            mpd.playId(id)
            refreshMpd()
        }
    }

    fun loadLyrics(file: String) = scope.launch {
        val request = ++lyricsRequest
        val current = { request == lyricsRequest && lyricsFile.value == file }
        if (lyricsFile.value != file) lyrics.value = null
        lyricsFile.value = file
        lyricsBusy.value = true
        try {
            var found = bridge.lyrics(file)
            var retries = 0
            while (found.source == "busy" && retries < LYRICS_RETRIES && current()) {
                retries++
                delay(LYRICS_RETRY_MS)
                if (!current()) return@launch
                found = bridge.lyrics(file)
            }
            if (!current()) return@launch
            if (found.source == "busy") lyricsFile.value = null else lyrics.value = found
        } catch (err: Exception) {
            if (current()) lyricsFile.value = null
        } finally {
            if (request == lyricsRequest) lyricsBusy.value = false
        }
    }
}

fun fmtTime(seconds: Double): String {
    val total = seconds.coerceAtLeast(0.0).toInt()
    return "%d:%02d".format(java.util.Locale.ROOT, total / 60, total % 60)
}
