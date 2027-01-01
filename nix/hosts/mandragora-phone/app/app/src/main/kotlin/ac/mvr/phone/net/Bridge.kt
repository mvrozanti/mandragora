package ac.mvr.phone.net

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.encodeToJsonElement
import kotlinx.serialization.json.put
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.RequestBody.Companion.asRequestBody

@Serializable
data class DesktopInfo(val ip: String, val host: String = "mandragora-desktop")

@Serializable
data class Ports(
    val mpd: Int = 6600,
    val ytdl: Int = 6685,
    val theme: Int = 6684,
    val mympd: Int = 6680,
    val bridge: Int = 6688,
    val code: Int = 4096,
    val claude: Int = 4097,
    val ask: Int = 6689,
    val plugin: Int = 6691,
    val mic: Int = 6692,
)

@Serializable
data class MusicInfo(val dir: String = "")

@Serializable
data class MusicIndex(val version: String = "", val unchanged: Boolean = false, val files: List<JsonArray> = emptyList())

@Serializable
data class HubGroup(val id: String, val label: String = id)

@Serializable
data class HubService(
    val name: String,
    val host: String,
    val group: String = "",
    val desc: String = "",
    val access: String = "priv",
    val where: String = "",
    val url: String? = null,
)

@Serializable
data class HubManifest(val groups: List<HubGroup> = emptyList(), val services: List<HubService> = emptyList())

@Serializable
data class BridgeConfig(
    val version: Int = 0,
    val desktop: DesktopInfo,
    val ports: Ports = Ports(),
    val music: MusicInfo = MusicInfo(),
    val hub: HubManifest = HubManifest(),
    val code: CodeBackends? = null,
    val phone: PhoneExpect = PhoneExpect(),
    val time: Double = 0.0,
)

@Serializable
data class ExpectedApp(val `package`: String, val name: String = `package`, val unrestricted: Boolean = false)

@Serializable
data class PhoneExpect(val apps: List<ExpectedApp> = emptyList())

@Serializable
data class Sink(val id: Int, val name: String, val volume: Int, val muted: Boolean = false, val default: Boolean = false)

@Serializable
data class VolumeState(val sink: Sink? = null, val sinks: List<Sink> = emptyList())

@Serializable
data class Lease(
    val owner: String = "desk",
    val file: String? = null,
    val elapsed: Double = 0.0,
    val playing: Boolean = false,
    val artist: String? = null,
    val title: String? = null,
    val duration: Double? = null,
    val since: Double = 0.0,
    val heartbeat: Double? = null,
    val device: String? = null,
)

@Serializable
data class LyricLine(val t: Double, val x: String)

@Serializable
data class Lyrics(val synced: List<LyricLine>? = null, val plain: String? = null, val source: String = "")

@Serializable
data class NowPlaying(
    val file: String? = null,
    val artist: String? = null,
    val title: String? = null,
    val album: String? = null,
    val duration: Double? = null,
    val elapsed: Double = 0.0,
    val playing: Boolean = false,
    val state: String? = null,
)

@Serializable
data class AppBuild(
    val versionCode: Int = 0,
    val versionName: String = "",
    val sha256: String = "",
    val size: Long = 0,
    val variant: String = "",
    val publishedAt: Double = 0.0,
    val error: String? = null,
)

class BridgeClient(private val baseUrl: () -> String, private val device: () -> String) {
    suspend fun config(): BridgeConfig = json.decodeFromString(Http.get("${baseUrl()}/api/config"))

    suspend fun volume(): VolumeState = json.decodeFromString(Http.get("${baseUrl()}/api/volume"))

    suspend fun setVolume(level: Int? = null, muted: Boolean? = null, sink: Int? = null, makeDefault: Boolean = false): VolumeState {
        val body = buildJsonObject {
            level?.let { put("volume", it) }
            muted?.let { put("muted", it) }
            sink?.let { put("sink", it) }
            if (makeDefault) put("default", true)
        }
        return json.decodeFromString(Http.post("${baseUrl()}/api/volume", body))
    }

    suspend fun stepVolume(step: Int): VolumeState =
        json.decodeFromString(Http.post("${baseUrl()}/api/volume", buildJsonObject { put("step", step) }))

    suspend fun lease(): Lease = json.decodeFromString(Http.get("${baseUrl()}/api/lease"))

    suspend fun takeLease(owner: String, file: String?, elapsed: Double?, playing: Boolean?): Lease {
        val body = buildJsonObject {
            put("owner", owner)
            put("device", device())
            file?.let { put("file", it) }
            elapsed?.let { put("elapsed", it) }
            playing?.let { put("playing", it) }
        }
        return json.decodeFromString(Http.post("${baseUrl()}/api/lease", body))
    }

    suspend fun heartbeat(song: MpdSong?, elapsed: Double, playing: Boolean): Lease {
        val body: JsonObject = buildJsonObject {
            song?.let {
                put("file", it.file)
                put("title", it.title)
                put("artist", it.artist)
                put("duration", it.duration)
            }
            put("elapsed", elapsed)
            put("playing", playing)
            put("device", device())
        }
        return json.decodeFromString(Http.post("${baseUrl()}/api/lease/position", body))
    }

    suspend fun lyrics(file: String): Lyrics {
        val encoded = java.net.URLEncoder.encode(file, "UTF-8").replace("+", "%20")
        return json.decodeFromString(Http.get("${baseUrl()}/api/lyrics?file=$encoded"))
    }

    fun fileUrl(file: String): String = "${baseUrl()}/api/file?file=" + java.net.URLEncoder.encode(file, "UTF-8").replace("+", "%20")

    suspend fun musicIndex(have: String?): MusicIndex =
        json.decodeFromString(Http.get("${baseUrl()}/api/music/index" + (have?.let { "?have=$it" } ?: ""), long = true))

    fun coverUrl(file: String): String = "${baseUrl()}/api/cover?file=" + java.net.URLEncoder.encode(file, "UTF-8").replace("+", "%20")

    suspend fun cover(file: String): ByteArray? = Http.bytes(coverUrl(file))

    suspend fun now(): NowPlaying = json.decodeFromString(Http.get("${baseUrl()}/api/now"))

    suspend fun money(): String = Http.get("${baseUrl()}/api/money")

    suspend fun moneyKeys(): MoneyKeys = parseMoneyKeys(Http.get("${baseUrl()}/api/money/keys"))

    suspend fun refreshMoney() { Http.post("${baseUrl()}/api/money/refresh", buildJsonObject { }) }

    suspend fun hub(): String = Http.get("${baseUrl()}/api/hub")

    suspend fun app(): AppBuild = json.decodeFromString(Http.get("${baseUrl()}/api/app"))

    suspend fun downloadApk(target: java.io.File, onProgress: (Long, Long) -> Unit) = withContext(Dispatchers.IO) {
        target.outputStream().use { out -> Http.download("${baseUrl()}/api/app/apk", out, onProgress) }
    }

    suspend fun load(): LoadState = json.decodeFromString(Http.get("${baseUrl()}/api/load"))

    suspend fun media(): MediaState = json.decodeFromString(Http.get("${baseUrl()}/api/media"))

    suspend fun mediaAction(player: String, action: String, position: Double? = null): MediaState =
        json.decodeFromString(
            Http.post("${baseUrl()}/api/media", buildJsonObject {
                put("player", player)
                put("action", action)
                if (position != null) put("position", position)
            }),
        )

    suspend fun retag(file: String, field: String, value: String): RetagResult =
        json.decodeFromString(
            Http.post("${baseUrl()}/api/media/retag", buildJsonObject {
                put("file", file)
                put("field", field)
                put("value", value)
            }),
        )

    fun mediaArtUrl(player: String, key: String): String =
        "${baseUrl()}/api/media/art?player=" + java.net.URLEncoder.encode(player, "UTF-8") + "&k=" + java.net.URLEncoder.encode(key, "UTF-8")

    suspend fun transcribe(audio: java.io.File): Transcript = json.decodeFromString(Http.upload("${baseUrl()}/api/transcribe", audio.asRequestBody("audio/mp4".toMediaType())))

    suspend fun powerState(): PowerState = json.decodeFromString(Http.get("${baseUrl()}/api/power"))

    suspend fun power(action: String): PowerResult = json.decodeFromString(Http.post("${baseUrl()}/api/power", buildJsonObject { put("action", action) }))

    suspend fun bluetoothState(): BluetoothState = json.decodeFromString(Http.get("${baseUrl()}/api/bluetooth"))

    suspend fun bluetooth(on: Boolean): BluetoothState = json.decodeFromString(Http.post("${baseUrl()}/api/bluetooth", buildJsonObject { put("on", on) }))

    suspend fun micState(): MicState = json.decodeFromString(Http.get("${baseUrl()}/api/mic"))

    suspend fun mic(on: Boolean): MicState = json.decodeFromString(Http.post("${baseUrl()}/api/mic", buildJsonObject { put("on", on) }))

    suspend fun clipboard(): ClipboardState = json.decodeFromString(Http.get("${baseUrl()}/api/clipboard"))

    suspend fun setClipboard(text: String) {
        Http.post("${baseUrl()}/api/clipboard", buildJsonObject { put("text", text) })
    }

    suspend fun kill(id: String): KillResult = json.decodeFromString(Http.post("${baseUrl()}/api/kill", buildJsonObject { put("id", id) }))

    suspend fun gpu(): GpuState = json.decodeFromString(Http.get("${baseUrl()}/api/gpu"))

    suspend fun metrics(range: String): MetricsFeed =
        json.decodeFromString(Http.get("${baseUrl()}/api/metrics?range=${java.net.URLEncoder.encode(range, "UTF-8")}"))

    suspend fun freeGpu(resident: GpuResident): FreeResult =
        json.decodeFromString(Http.post("${baseUrl()}/api/gpu/free", buildJsonObject {
            put("what", resident.kind)
            put("name", resident.name)
        }))

    suspend fun phoneNote(key: String, pkg: String, app: String, title: String, text: String) {
        Http.post("${baseUrl()}/api/phone/notify", buildJsonObject {
            put("key", key)
            put("package", pkg)
            put("app", app)
            put("title", title)
            put("text", text)
        })
    }

    suspend fun phoneNoteGone(key: String) {
        Http.post("${baseUrl()}/api/phone/notify/dismiss", buildJsonObject {
            put("key", key)
        })
    }

    suspend fun reportAudit(versionCode: Int, checks: List<HostCheck>) {
        Http.post("${baseUrl()}/api/phone/audit", json.encodeToJsonElement(AuditReport(versionCode, checks)))
    }

    suspend fun reportAdb(port: Int) {
        Http.post("${baseUrl()}/api/phone/adb", buildJsonObject { put("port", port) })
    }

    suspend fun inbox(after: Long, waitSeconds: Int, app: Long? = null, forward: Boolean? = null, mail: String? = null): InboxView {
        val seen = (app?.let { "&app=$it" } ?: "") + (forward?.let { "&forward=" + if (it) 1 else 0 } ?: "") +
            (mail?.let { "&mail=" + java.net.URLEncoder.encode(it, "UTF-8") } ?: "")
        return json.decodeFromString(Http.get("${baseUrl()}/api/inbox?after=$after&wait=$waitSeconds$seen", long = true))
    }

    suspend fun setForward(on: Boolean): Forward =
        json.decodeFromString(Http.post("${baseUrl()}/api/phone/forward", buildJsonObject { put("on", on) }))

    suspend fun inboxRead(upTo: Long) { Http.post("${baseUrl()}/api/inbox/read", buildJsonObject { put("upTo", upTo) }) }

    suspend fun inboxDrop(id: Long? = null, upTo: Long? = null) {
        Http.post("${baseUrl()}/api/inbox/drop", buildJsonObject {
            id?.let { put("id", it) }
            upTo?.let { put("upTo", it) }
        })
    }

    suspend fun mail(folder: String): String = Http.get("${baseUrl()}/api/mail?folder=" + java.net.URLEncoder.encode(folder, "UTF-8"))

    /** Has the desktop fetch from Hotmail and waits for it, about half a minute. */
    suspend fun mailRefresh(): MailRefresh = json.decodeFromString(Http.post("${baseUrl()}/api/mail/refresh", buildJsonObject { }, long = true))

    suspend fun mailMessage(id: String): MailMessageDetail =
        parseMailMessage(Http.get("${baseUrl()}/api/mail/message?id=" + java.net.URLEncoder.encode(id, "UTF-8")))

    suspend fun mailFile(id: String, part: String, out: java.io.OutputStream, onProgress: (Long, Long) -> Unit) =
        Http.download("${baseUrl()}/api/mail/file?id=" + java.net.URLEncoder.encode(id, "UTF-8") + "&part=" + java.net.URLEncoder.encode(part, "UTF-8"), out, onProgress)

    suspend fun mailMove(id: String, from: String, to: String) {
        Http.post("${baseUrl()}/api/mail/move", buildJsonObject {
            put("id", id)
            put("from", from)
            put("to", to)
        })
    }

    suspend fun mailRead(id: String) {
        Http.post("${baseUrl()}/api/mail/read", buildJsonObject { put("id", id) })
    }

    // Patient, because giving up on a send that is still going invites sending it twice.
    suspend fun mailSend(to: String, subject: String, text: String, answers: String?) {
        Http.post("${baseUrl()}/api/mail/send", buildJsonObject {
            put("to", to)
            put("subject", subject)
            put("text", text)
            answers?.let { put("answers", it) }
        }, long = true)
    }
}

@Serializable
data class InboxItem(
    val id: Long,
    val ts: Double = 0.0,
    val title: String = "",
    val text: String = "",
    val source: String = "",
    val open: String? = null,
    val link: String? = null,
    val level: String = "info",
    val ref: JsonObject? = null,
) {
    val alert: Boolean get() = level == "alert"
    val siren: Boolean get() = level == "siren"
}

@Serializable
data class InboxView(val items: List<InboxItem> = emptyList(), val last: Long = 0, val read: Long = 0, val app: Long = 0, val forward: Boolean? = null, val mail: String = "")

@Serializable
data class Forward(val on: Boolean = true)

@Serializable
data class Psi(val some10: Double = 0.0, val some60: Double = 0.0, val full10: Double = 0.0, val full60: Double = 0.0)

@Serializable
data class Pressure(val memory: Psi = Psi(), val cpu: Psi = Psi(), val io: Psi = Psi())

@Serializable
data class MemInfo(val total: Long = 0, val available: Long = 0, val swapTotal: Long = 0, val swapFree: Long = 0)

@Serializable
data class Hog(val id: String, val unit: String = id, val kind: String = "", val name: String = unit, val mem: Long = 0, val swap: Long = 0, val cpu: Double = 0.0, val procs: Int = 0, val killable: Boolean = true)

@Serializable
data class LoadState(val ts: Double = 0.0, val pressure: Pressure = Pressure(), val memory: MemInfo = MemInfo(), val hogs: List<Hog> = emptyList())

@Serializable
data class DesktopMedia(
    val player: String,
    val status: String = "",
    val title: String = "",
    val artist: String = "",
    val url: String = "",
    val source: String = "",
    val position: Double = 0.0,
    val length: Double = 0.0,
    val art: String = "",
) {
    val playing: Boolean get() = status == "Playing"
    val label: String get() = title.ifEmpty { source }
    val byline: String get() = listOfNotNull(artist.takeIf { it.isNotEmpty() }, "$source on the desktop").joinToString(" · ")
}

@Serializable
data class MediaState(val players: List<DesktopMedia> = emptyList())

@Serializable
data class RetagResult(val ok: Boolean = false, val field: String = "", val value: String = "", val error: String? = null)

@Serializable
data class Transcript(val text: String = "", val language: String? = null, val duration: Double? = null)

@Serializable
data class PowerState(val uptime: Double? = null, val switching: Boolean = false)

@Serializable
data class BluetoothState(val on: Boolean? = null)

@Serializable
data class MicState(val on: Boolean = false, val receiving: Boolean = false, val listeners: List<String> = emptyList())

@Serializable
data class ClipboardState(val text: String = "", val rev: String = "")

@Serializable
data class PowerResult(val action: String? = null, val error: String? = null)

@Serializable
data class KillResult(val killed: String? = null, val name: String? = null, val procs: Int = 0, val error: String? = null)

@Serializable
data class GpuInfo(val name: String = "", val memUsed: Long = 0, val memTotal: Long = 0, val util: Double = 0.0, val temp: Double = 0.0, val power: Double = 0.0)

@Serializable
data class GpuParty(val name: String = "", val pid: Int = 0, val since: Double = 0.0, val expected: Double? = null)

@Serializable
data class GpuLock(val holder: GpuParty? = null, val unmanaged: GpuParty? = null, val error: String? = null)

@Serializable
data class GpuProc(
    val pid: Int = 0,
    val name: String = "",
    val kind: String = "",
    val mem: Long = 0,
    val unit: String = "",
    val holder: Boolean = false,
    val outside: Boolean = false,
)

@Serializable
data class GpuResident(val kind: String, val name: String, val mem: Long = 0)

@Serializable
data class GpuState(
    val ts: Double = 0.0,
    val gpu: GpuInfo? = null,
    val lock: GpuLock = GpuLock(),
    val procs: List<GpuProc> = emptyList(),
    val residents: List<GpuResident> = emptyList(),
)

@Serializable
data class FreeResult(val freed: String? = null, val error: String? = null)

@Serializable
data class HostCheck(val id: String, val label: String, val ok: Boolean?, val detail: String = "", val fix: String? = null)

@Serializable
data class AuditReport(val versionCode: Int, val checks: List<HostCheck>)
