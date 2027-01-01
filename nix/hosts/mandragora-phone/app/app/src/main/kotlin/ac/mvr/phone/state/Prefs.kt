package ac.mvr.phone.state

import android.content.Context
import android.content.SharedPreferences
import ac.mvr.phone.net.MAIL_INBOX
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import org.json.JSONObject
import java.util.UUID

val CARDS = listOf(
    "music", "inbox", "mail", "money", "hub", "code", "ask", "launch", "voice", "mic", "plugin",
    "watch", "share", "files", "clipboard", "panic", "gpu", "metrics", "power", "bluetooth",
)

class Prefs(context: Context) {
    private val sp: SharedPreferences = context.getSharedPreferences("mandragora", Context.MODE_PRIVATE)

    private val unitFlow = MutableStateFlow(sp.getString("unit", "brl") ?: "brl")
    val unit: StateFlow<String> = unitFlow

    private val hiddenFlow = MutableStateFlow(sp.getBoolean("hiddenAmounts", false))
    val hiddenAmounts: StateFlow<Boolean> = hiddenFlow

    private val orderFlow = MutableStateFlow(readOrder())
    val cardOrder: StateFlow<List<String>> = orderFlow

    private val disabledFlow = MutableStateFlow(readDisabled())
    val disabledCards: StateFlow<Set<String>> = disabledFlow

    private val collapsedFlow = MutableStateFlow(readCollapsed())
    val collapsedCards: StateFlow<Set<String>> = collapsedFlow

    private val autoplayFlow = MutableStateFlow(sp.getBoolean("autoplaySkip", true))
    val autoplaySkip: StateFlow<Boolean> = autoplayFlow

    private val squashFlow = MutableStateFlow(sp.getBoolean("squashCalls", true))
    val squashCalls: StateFlow<Boolean> = squashFlow

    private val hideClosedFlow = MutableStateFlow(sp.getBoolean("hideClosed", true))
    val hideClosed: StateFlow<Boolean> = hideClosedFlow

    private val usageExactFlow = MutableStateFlow(sp.getBoolean("usageExact", false))
    val usageExact: StateFlow<Boolean> = usageExactFlow

    private val clicksFlow = MutableStateFlow(readClicks())
    val hubClicks: StateFlow<Map<String, Int>> = clicksFlow

    private val listenFlow = MutableStateFlow(sp.getBoolean("inboxListen", true))
    val inboxListen: StateFlow<Boolean> = listenFlow

    private val clipboardMirrorFlow = MutableStateFlow(sp.getBoolean("clipboardMirror", false))
    val clipboardMirror: StateFlow<Boolean> = clipboardMirrorFlow

    private val filesNewestFlow = MutableStateFlow(sp.getBoolean("filesNewest", false))
    val filesNewest: StateFlow<Boolean> = filesNewestFlow

    fun setFilesNewest(value: Boolean) {
        filesNewestFlow.value = value
        sp.edit().putBoolean("filesNewest", value).apply()
    }

    private val mailFolderFlow = MutableStateFlow(sp.getString("mailFolder", null) ?: MAIL_INBOX)
    val mailFolder: StateFlow<String> = mailFolderFlow

    private val mailNotifyFlow = MutableStateFlow(sp.getBoolean("mailNotify", true))
    val mailNotify: StateFlow<Boolean> = mailNotifyFlow

    fun setMailFolder(value: String) {
        mailFolderFlow.value = value
        sp.edit().putString("mailFolder", value).apply()
    }

    fun setMailNotify(value: Boolean) {
        mailNotifyFlow.value = value
        sp.edit().putBoolean("mailNotify", value).apply()
    }

    private val voiceTaskFlow = MutableStateFlow(sp.getString("voiceTask", "transcribe") ?: "transcribe")
    val voiceTask: StateFlow<String> = voiceTaskFlow

    private val voiceLangFlow = MutableStateFlow(sp.getString("voiceLang", "") ?: "")
    val voiceLang: StateFlow<String> = voiceLangFlow

    fun setInboxListen(value: Boolean) {
        listenFlow.value = value
        sp.edit().putBoolean("inboxListen", value).apply()
    }

    fun setClipboardMirror(value: Boolean) {
        clipboardMirrorFlow.value = value
        sp.edit().putBoolean("clipboardMirror", value).apply()
    }

    fun setVoiceTask(value: String) {
        voiceTaskFlow.value = value
        sp.edit().putString("voiceTask", value).apply()
    }

    fun setVoiceLang(value: String) {
        voiceLangFlow.value = value
        sp.edit().putString("voiceLang", value).apply()
    }

    var talkEngine: String
        get() = sp.getString("talkEngine", "") ?: ""
        set(value) = sp.edit().putString("talkEngine", value).apply()

    var talkVoicePt: String
        get() = sp.getString("talkVoicePt", "") ?: ""
        set(value) = sp.edit().putString("talkVoicePt", value).apply()

    var talkVoiceEn: String
        get() = sp.getString("talkVoiceEn", "") ?: ""
        set(value) = sp.edit().putString("talkVoiceEn", value).apply()

    // The desktop voice voice mode speaks in; empty is the phone's own engine.
    var talkDesk: String
        get() = sp.getString("talkDesk", "") ?: ""
        set(value) = sp.edit().putString("talkDesk", value).apply()

    var talkRate: Float
        get() = sp.getFloat("talkRate", 1f)
        set(value) = sp.edit().putFloat("talkRate", value).apply()

    var inboxNotified: Long
        get() = sp.getLong("inboxNotified", -1L)
        set(value) = sp.edit().putLong("inboxNotified", value).apply()

    var alarmAccepted: Long
        get() = sp.getLong("alarmAccepted", 0L)
        set(value) = sp.edit().putLong("alarmAccepted", value).apply()

    var pluginFolders: Set<String>
        get() = sp.getStringSet("pluginFolders", null)?.toSet().orEmpty()
        set(value) {
            if (value != pluginFolders) sp.edit().putStringSet("pluginFolders", value).remove("pluginFolder").apply()
        }

    var voiceHistory: String?
        get() = sp.getString("voiceHistory", null)
        set(value) = putIfChanged("voiceHistory", value)

    fun setUnit(value: String) {
        unitFlow.value = value
        sp.edit().putString("unit", value).apply()
    }

    fun setAutoplaySkip(value: Boolean) {
        autoplayFlow.value = value
        sp.edit().putBoolean("autoplaySkip", value).apply()
    }

    fun setSquashCalls(value: Boolean) {
        squashFlow.value = value
        sp.edit().putBoolean("squashCalls", value).apply()
    }

    fun setHideClosed(value: Boolean) {
        hideClosedFlow.value = value
        sp.edit().putBoolean("hideClosed", value).apply()
    }

    fun setUsageExact(value: Boolean) {
        usageExactFlow.value = value
        sp.edit().putBoolean("usageExact", value).apply()
    }

    fun setCardOrder(value: List<String>) {
        val next = normalizeOrder(value)
        orderFlow.value = next
        sp.edit().putString("cardOrder", next.joinToString(",")).apply()
    }

    fun setCardDisabled(card: String, disabled: Boolean) {
        val next = disabledFlow.value.toMutableSet().apply { if (disabled) add(card) else remove(card) }
        disabledFlow.value = next
        sp.edit().putString("disabledCards", next.joinToString(",")).apply()
    }

    fun setCardCollapsed(card: String, collapsed: Boolean) {
        val next = collapsedFlow.value.toMutableSet().apply { if (collapsed) add(card) else remove(card) }
        collapsedFlow.value = next
        sp.edit().putString("collapsedCards", next.joinToString(",")).apply()
    }

    private fun readDisabled(): Set<String> =
        sp.getString("disabledCards", null)?.split(',')?.filter { it in CARDS }?.toSet() ?: emptySet()

    private fun readCollapsed(): Set<String> =
        sp.getString("collapsedCards", null)?.split(',')?.filter { it in CARDS }?.toSet() ?: emptySet()

    private fun readOrder(): List<String> = normalizeOrder(sp.getString("cardOrder", null)?.split(',') ?: emptyList())

    private fun normalizeOrder(value: List<String>): List<String> {
        val known = value.filter { it in CARDS }.distinct()
        return known + CARDS.filter { it !in known }
    }

    fun setHiddenAmounts(value: Boolean) {
        hiddenFlow.value = value
        sp.edit().putBoolean("hiddenAmounts", value).apply()
    }

    fun bumpClick(host: String) {
        val next = clicksFlow.value.toMutableMap()
        next[host] = (next[host] ?: 0) + 1
        clicksFlow.value = next
        val obj = JSONObject()
        next.forEach { (k, v) -> obj.put(k, v) }
        sp.edit().putString("hubClicks", obj.toString()).apply()
    }

    val deviceId: String by lazy {
        sp.getString("deviceId", null) ?: UUID.randomUUID().toString().also { sp.edit().putString("deviceId", it).apply() }
    }

    var iconBucket: Int
        get() = sp.getInt("iconBucket", 8)
        set(value) = sp.edit().putInt("iconBucket", value).apply()

    var lastMoney: String?
        get() = sp.getString("lastMoney", null)
        set(value) = putIfChanged("lastMoney", value)

    var lastMail: String?
        get() = sp.getString("mailAnswer", null)
        set(value) = putIfChanged("mailAnswer", value)

    var lastMailPalette: String?
        get() = sp.getString("lastMailPalette", null)
        set(value) = putIfChanged("lastMailPalette", value)

    var lastHub: String?
        get() = sp.getString("lastHub", null)
        set(value) = putIfChanged("lastHub", value)

    var lastCodeSession: String?
        get() = sp.getString("lastCodeSession", null)
        set(value) = putIfChanged("lastCodeSession", value)

    var lastCodeDir: String?
        get() = sp.getString("lastCodeDir", null)
        set(value) = putIfChanged("lastCodeDir", value)

    // The desktop's last answer about itself, so the sessions still open when
    // the phone bridge, which gives it, is down as the app starts.
    var desktop: String?
        get() = sp.getString("desktop", null)
        set(value) = putIfChanged("desktop", value)

    var codeModel: String?
        get() = sp.getString("codeModel", null)
        set(value) = putIfChanged("codeModel", value)

    private fun putIfChanged(key: String, value: String?) {
        if (sp.getString(key, null) == value) return
        sp.edit().putString(key, value).apply()
    }

    private fun readClicks(): Map<String, Int> {
        val raw = sp.getString("hubClicks", null) ?: return emptyMap()
        return runCatching {
            val obj = JSONObject(raw)
            obj.keys().asSequence().associateWith { obj.getInt(it) }
        }.getOrDefault(emptyMap())
    }
}
