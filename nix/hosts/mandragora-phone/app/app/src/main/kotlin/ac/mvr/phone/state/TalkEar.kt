package ac.mvr.phone.state

import ac.mvr.phone.logic.EndOfSpeech
import ac.mvr.phone.logic.Heard
import ac.mvr.phone.logic.whisperNoise
import ac.mvr.phone.play.Voice
import android.os.SystemClock
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import java.io.File

private const val TICK_MS = 100L
private const val FULL_LEVEL = 12_000f
private val SPOKEN_LANGUAGES = setOf("pt", "en")

// The listening half of voice mode: records until the pause that ends a
// sentence, then has the desktop's Whisper write it down. Whisper also names
// the language, which the spoken half answers in.
class TalkEar(private val store: Store, private val onPhase: (TalkPhase) -> Unit) {
    val level = MutableStateFlow(0f)
    val heard = MutableStateFlow("")
    var lang = "pt"
        private set

    private var voice: Voice? = null

    @Volatile private var cutShort = false

    fun open() {
        heard.value = ""
        voice = Voice(store.appContext, "talk.m4a")
    }

    fun close() {
        voice?.cancel()
        voice = null
        level.value = 0f
    }

    fun cut() {
        cutShort = true
    }

    // Null when nobody spoke for the whole wait, empty when what was heard is
    // not worth a turn.
    suspend fun hear(now: TalkPhase): String? {
        val mic = checkNotNull(voice)
        onPhase(now)
        val verdict = listen(mic)
        val audio = if (verdict == Heard.SPOKE) mic.finish() else null.also { mic.cancel() }
        return when {
            verdict == Heard.NOTHING -> null
            audio == null -> ""
            else -> transcribe(audio)
        }
    }

    private suspend fun listen(mic: Voice): Heard {
        cutShort = false
        check(mic.start()) { "the microphone is busy" }
        val ear = EndOfSpeech()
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

    private suspend fun transcribe(audio: File): String {
        onPhase(TalkPhase.HEARING)
        val result = try {
            store.bridge.transcribe(audio)
        } finally {
            audio.delete()
        }
        result.language?.takeIf { it in SPOKEN_LANGUAGES }?.let { lang = it }
        val text = result.text.trim()
        val noise = whisperNoise(text)
        if (!noise) heard.value = text
        return if (noise) "" else text
    }
}
