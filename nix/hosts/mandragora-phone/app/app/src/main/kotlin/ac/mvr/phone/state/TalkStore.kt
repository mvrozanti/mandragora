package ac.mvr.phone.state

import ac.mvr.phone.logic.PHONE_VOICE
import ac.mvr.phone.logic.Phrases
import ac.mvr.phone.logic.askAloud
import ac.mvr.phone.logic.pickSpoken
import ac.mvr.phone.logic.replyAfter
import ac.mvr.phone.logic.speakable
import ac.mvr.phone.logic.speechChunks
import ac.mvr.phone.logic.speechFailure
import ac.mvr.phone.logic.spokenPrompt
import ac.mvr.phone.logic.turnOver
import ac.mvr.phone.net.SttClient
import ac.mvr.phone.play.DeskSpeaker
import ac.mvr.phone.play.Speaker
import ac.mvr.phone.play.TalkFocus
import ac.mvr.phone.play.TalkService
import android.os.SystemClock
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.collectLatest
import kotlinx.coroutines.job
import kotlinx.coroutines.launch
import java.io.IOException

enum class TalkPhase { LISTENING, HEARING, WORKING, SPEAKING, ASKING }

private const val TICK_MS = 100L
private const val TRIES = 2
private const val DESK_PATIENCE_MS = 15_000L
private val DESK_LANGS = setOf("pt", "en")

// Voice mode for the code screen: the phone listens until a long pause, the
// desktop's Whisper writes it down, the session gets it with a note asking for
// a reply meant to be heard, and the phone's own voice reads that reply back
// before listening again; talking over the voice, or a tap, stops it at once.
// A dialog the session opens on the way is read out and answered by voice.
// TalkService keeps it going while another app is in front or the screen is
// off. The reply is read by the phone's own engine, or by a desktop voice
// picked in the voice picker; when the desktop cannot speak, the phone's voice
// reads the rest.
class TalkStore(private val store: Store) {
    private val code get() = store.code
    private val stt = SttClient { store.bridgeUrl }
    private val dialogs = TalkDialogs(store.code)

    private val phaseFlow = MutableStateFlow<TalkPhase?>(null)
    val phase: StateFlow<TalkPhase?> = phaseFlow
    val ear = TalkEar(store) { phaseFlow.value = it }

    private var job: Job? = null
    private var speaker: Speaker? = null
    private val desk = DeskSpeaker(stt)
    private var deskWarned = false

    @Volatile private var hushed = false

    // Set by TalkService while it holds the microphone. Without it Android
    // mutes the app once it is off the screen, and voice mode ends there.
    @Volatile var outlivesScreen = false

    val voices = TalkVoices(store, stt, desk) { job?.isActive == true }
    private val phrases: Phrases get() = Phrases(ear.lang)

    fun start() {
        if (job?.isActive == true) return
        phaseFlow.value = TalkPhase.LISTENING
        deskWarned = false
        voices.stopPreview()
        TalkService.start(store.appContext)
        store.scope.launch { runCatching { stt.warmup(store.prefs.talkDesk) } }
        val before = job
        job = store.scope.launch {
            before?.join()
            val talking = Speaker(store.appContext, store.prefs.talkEngine).also { speaker = it }
            val focus = TalkFocus(store.appContext)
            ear.open()
            focus.hold()
            // The code screen follows the session only while it is shown, so off
            // the screen voice mode has to, or it would never hear the reply.
            val away = launch {
                store.foreground.collectLatest { shown -> if (!shown) { if (outlivesScreen) code.watchCurrent() else end() } }
            }
            try {
                converse()
            } catch (err: CancellationException) {
                throw err
            } catch (err: IOException) {
                store.report(err)
            } catch (err: IllegalStateException) {
                store.report(err)
            } finally {
                away.cancel()
                ear.close()
                focus.release()
                talking.close()
                speaker = null
                if (job === coroutineContext.job) phaseFlow.value = null
            }
        }
    }

    // The screen is free the moment he ends it, whatever is still winding down.
    fun end() {
        job?.cancel()
        phaseFlow.value = null
    }

    // The one button beside the status line: sends a sentence before the
    // pause would, cuts the voice short to talk, or stops the session's turn.
    fun act() {
        when (phaseFlow.value) {
            TalkPhase.LISTENING, TalkPhase.ASKING -> ear.cut()
            TalkPhase.SPEAKING -> hush()
            TalkPhase.WORKING -> code.stop()
            TalkPhase.HEARING, null -> Unit
        }
    }

    private fun hush() {
        hushed = true
        desk.stop()
        speaker?.stop()
    }

    private suspend fun converse() {
        var text = ear.hear(TalkPhase.LISTENING)
        while (text != null) {
            if (text.isNotEmpty()) turn(text)
            text = ear.hear(TalkPhase.LISTENING)
        }
    }

    private suspend fun turn(text: String) {
        val seen = code.entries.value.map { it.info.id }.toSet()
        phaseFlow.value = TalkPhase.WORKING
        code.talk(spokenPrompt(text))
        val reply = follow(seen)
        val words = reply?.let { speakable(it, phrases.restOnScreen) }.orEmpty()
        say(words.ifBlank { phrases.done })
    }

    private suspend fun say(text: String) {
        phaseFlow.value = TalkPhase.SPEAKING
        hushed = false
        val audible = { desk.audible || speaker?.audible == true }
        ear.overVoice(audible, ::hush) {
            val prefs = store.prefs
            val rest = if (prefs.talkDesk != PHONE_VOICE && ear.lang in DESK_LANGS) sayOnDesk(text, prefs.talkDesk) else text
            if (rest.isNotBlank() && !hushed) {
                val voice = if (ear.lang == "en") prefs.talkVoiceEn else prefs.talkVoicePt
                val spoke = speaker?.say(rest, ear.lang, voice, prefs.talkRate) ?: false
                check(spoke || hushed) { "this phone has no text-to-speech voice ready" }
            }
        }
    }

    // What the desktop voice left unsaid: nothing, unless it failed partway.
    private suspend fun sayOnDesk(text: String, voice: String): String {
        val chunks = speechChunks(text)
        val spoken = desk.say(chunks, ear.lang, voice, store.prefs.talkRate, DESK_PATIENCE_MS)
        val error = spoken.error
        if (error == null || desk.halted || hushed) return ""
        if (!deskWarned) {
            deskWarned = true
            store.report(IllegalStateException("the desktop voice failed (${speechFailure(error.message)}); the phone's voice reads instead"))
        }
        return chunks.drop(spoken.played).joinToString(" ")
    }

    private suspend fun follow(seen: Set<String>): String? {
        var quietSince = -1L
        var asked: String? = null
        var reply: String? = null
        var over = false
        while (!over) {
            val sid = code.current.value?.id
            val dialog = dialogs.of(sid, phrases)
            if (dialog != null && dialog.key != asked) {
                asked = dialog.key
                answer(dialog)
                ear.forget()
                phaseFlow.value = TalkPhase.WORKING
            }
            val now = SystemClock.elapsedRealtime()
            val waiting = sid == null || dialog != null || code.statuses.value[sid]?.type == "busy" || code.pending.value.any { it.sessionId == sid }
            quietSince = if (waiting) -1L else if (quietSince < 0) now else quietSince
            reply = replyAfter(code.entries.value, seen)
            over = quietSince >= 0 && turnOver(now - quietSince, reply != null)
            if (!over) delay(TICK_MS)
        }
        return reply
    }

    private suspend fun answer(dialog: TalkDialog) {
        if (!dialog.voiced) {
            say(phrases.lookAtScreen)
            return
        }
        say(askAloud(dialog.question, dialog.labels, phrases))
        var tries = 0
        var settled = false
        while (!settled && tries < TRIES) {
            tries += 1
            val said = ear.hear(TalkPhase.ASKING).orEmpty()
            val open = dialogs.of(code.current.value?.id, phrases)?.key == dialog.key
            settled = !open || dialog.reply(pickSpoken(said, dialog.labels), said)
            if (!settled) say(if (tries < TRIES) phrases.didNotGet else phrases.lookAtScreen)
        }
    }
}
