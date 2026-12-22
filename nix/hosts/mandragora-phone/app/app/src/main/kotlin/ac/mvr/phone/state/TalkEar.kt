package ac.mvr.phone.state

import ac.mvr.phone.logic.BargeIn
import ac.mvr.phone.logic.EndOfSpeech
import ac.mvr.phone.logic.Heard
import ac.mvr.phone.logic.hushOnly
import ac.mvr.phone.logic.whisperNoise
import ac.mvr.phone.play.Voice
import android.media.MediaRecorder
import android.os.SystemClock
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.launch
import java.io.File

private const val TICK_MS = 100L
// MediaRecorder's level is the loudest sample of the AAC frames encoded since
// the last call, 64 ms each at 16 kHz: polled faster it reads 0 between them.
private const val BARGE_TICK_MS = 80L
private const val LEAD_IN_MS = 600L
private const val FULL_LEVEL = 12_000f
private val SPOKEN_LANGUAGES = setOf("pt", "en")

// A turn he began by talking over the voice: the recording that heard him,
// when he started, and the room's noise it measured.
private class Taken(val mic: Voice, val onset: Long, val room: Double)

// The listening half of voice mode: records until the pause that ends his
// turn, then has the desktop's Whisper write it down. Whisper also names the
// language, which the spoken half answers in. While a reply is spoken it
// listens too, and talking over the voice stops it and starts his turn.
class TalkEar(private val store: Store, private val onPhase: (TalkPhase) -> Unit) {
    val level = MutableStateFlow(0f)
    val heard = MutableStateFlow("")
    var lang = "pt"
        private set

    private var voice: Voice? = null

    @Volatile private var cutShort = false

    private var taken: Taken? = null

    fun open() {
        heard.value = ""
        voice = Voice(store.appContext, "talk.m4a")
    }

    fun close() {
        voice?.cancel()
        voice = null
        taken?.mic?.cancel()
        taken = null
        level.value = 0f
    }

    fun cut() {
        cutShort = true
    }

    // Drops a turn begun over the voice when no listening follows the voice.
    fun forget() {
        taken?.mic?.cancel()
        taken = null
    }

    // Null when nobody spoke for the whole wait, empty when what was heard is
    // not worth a turn.
    suspend fun hear(now: TalkPhase): String? {
        val barged = taken.also { taken = null }
        val mic = barged?.mic ?: checkNotNull(voice)
        onPhase(now)
        val verdict = listen(mic, barged)
        val from = barged?.let { it.onset - LEAD_IN_MS - mic.startedAt } ?: 0L
        val audio = if (verdict == Heard.SPOKE) mic.finish(from) else null.also { mic.cancel() }
        return when {
            verdict == Heard.NOTHING -> null
            audio == null -> ""
            else -> transcribe(audio, keep = now == TalkPhase.LISTENING)
        }
    }

    // Runs [speak] while the microphone listens for him talking over it. When
    // he does, [hush] cuts the voice and the recording that heard him, from
    // just before he began, becomes his next turn.
    suspend fun overVoice(audible: () -> Boolean, hush: () -> Unit, speak: suspend () -> Unit) {
        val mic = Voice(store.appContext, "over.m4a", MediaRecorder.AudioSource.VOICE_COMMUNICATION)
        if (!mic.start()) {
            speak()
            return
        }
        try {
            coroutineScope {
                val watching = launch { watch(mic, audible, hush) }
                try {
                    speak()
                } finally {
                    watching.cancel()
                }
            }
        } finally {
            if (taken?.mic !== mic) mic.cancel()
        }
    }

    private suspend fun watch(mic: Voice, audible: () -> Boolean, hush: () -> Unit) {
        val barge = BargeIn()
        while (true) {
            delay(BARGE_TICK_MS)
            if (barge.feed(mic.level(), SystemClock.elapsedRealtime(), audible())) break
        }
        taken = Taken(mic, barge.onset, barge.room)
        hush()
    }

    private suspend fun listen(mic: Voice, barged: Taken?): Heard {
        cutShort = false
        val ear = EndOfSpeech()
        if (barged == null) check(mic.start()) { "the microphone is busy" } else ear.spokeAt(SystemClock.elapsedRealtime(), barged.room)
        var verdict = Heard.LISTENING
        while (verdict == Heard.LISTENING) {
            delay(TICK_MS)
            val sample = mic.level()
            level.value = (sample / FULL_LEVEL).coerceIn(0f, 1f)
            verdict = if (cutShort) Heard.SPOKE else ear.feed(sample, SystemClock.elapsedRealtime())
        }
        level.value = 0f
        return verdict
    }

    // A turn the desktop did not write down, or that he left before it did, is
    // kept by the message box to send from there; an answer to a dialog is not.
    private suspend fun transcribe(audio: File, keep: Boolean): String {
        onPhase(TalkPhase.HEARING)
        var written = false
        val result = try {
            store.bridge.transcribe(audio).also { written = true }
        } finally {
            if (keep && !written) store.dictation.keep(audio) else audio.delete()
        }
        result.language?.takeIf { it in SPOKEN_LANGUAGES }?.let { lang = it }
        val text = result.text.trim()
        val noise = whisperNoise(text) || hushOnly(text)
        if (!noise) heard.value = text
        return if (noise) "" else text
    }
}
