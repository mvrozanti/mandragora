package ac.mvr.phone.play

import android.content.Context
import android.media.AudioAttributes
import android.media.AudioFocusRequest
import android.media.AudioManager
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import ac.mvr.phone.logic.VoiceOption
import ac.mvr.phone.logic.speechLocale
import ac.mvr.phone.logic.voiceTag
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.withTimeoutOrNull
import java.util.Locale

private const val READY_MS = 5_000L

private val SPEECH: AudioAttributes = AudioAttributes.Builder()
    .setUsage(AudioAttributes.USAGE_ASSISTANT)
    .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
    .build()

// Holds the phone's audio for the whole conversation, so the app's own music
// pauses rather than talking over the voice or into the microphone.
class TalkFocus(context: Context) {
    private val audio = context.applicationContext.getSystemService(AudioManager::class.java)
    private val focus = AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT).setAudioAttributes(SPEECH).build()

    fun hold() {
        audio.requestAudioFocus(focus)
    }

    fun release() {
        audio.abandonAudioFocusRequest(focus)
    }
}

// The phone's own text-to-speech engine: instant, offline, and off the GPU the
// desktop's Whisper needs. One utterance at a time; cancelling the caller stops
// the voice mid-word. An empty engine is the phone's default one.
class Speaker(context: Context, engine: String = "") {
    private val app = context.applicationContext
    private val ready = CompletableDeferred<Boolean>()
    private val tts = TextToSpeech(app, { status -> ready.complete(status == TextToSpeech.SUCCESS) }, engine.ifEmpty { null })
    @Volatile private var finished: CompletableDeferred<Unit>? = null

    @Volatile private var turn = 0

    init {
        tts.setAudioAttributes(SPEECH)
        tts.setOnUtteranceProgressListener(object : UtteranceProgressListener() {
            override fun onStart(utteranceId: String?) = Unit
            override fun onDone(utteranceId: String?) = settle(utteranceId)

            @Deprecated("Deprecated in Java")
            override fun onError(utteranceId: String?) = settle(utteranceId)
            override fun onError(utteranceId: String?, errorCode: Int) = settle(utteranceId)
            override fun onStop(utteranceId: String?, interrupted: Boolean) = settle(utteranceId)
        })
    }

    private fun settle(id: String?) {
        if (id == "last-$turn") finished?.complete(Unit)
    }

    private suspend fun usable(): Boolean = withTimeoutOrNull(READY_MS) { ready.await() } == true

    // Some engines throw from their voice list while a voice downloads.
    private fun installed(): List<android.speech.tts.Voice> = runCatching { tts.voices.orEmpty().toList() }.getOrDefault(emptyList())

    suspend fun voices(): List<VoiceOption> = if (!usable()) emptyList() else installed().map { voice ->
        val missing = TextToSpeech.Engine.KEY_FEATURE_NOT_INSTALLED in voice.features.orEmpty()
        VoiceOption(voice.name, voiceTag(voice.locale), voice.isNetworkConnectionRequired, !missing, voice.quality)
    }

    suspend fun engines(): List<Pair<String, String>> = if (!usable()) emptyList() else tts.engines.map { it.name to it.label }

    fun defaultEngine(): String = tts.defaultEngine.orEmpty()

    // A voice picked by name wins; without one, or when this engine does not
    // have it, the engine picks its own voice for the language.
    private fun pick(lang: String, voice: String) {
        val chosen = installed().firstOrNull { it.name == voice && voice.isNotEmpty() }
        if (chosen != null && tts.setVoice(chosen) == TextToSpeech.SUCCESS) return
        if (tts.setLanguage(speechLocale(lang)) < TextToSpeech.LANG_AVAILABLE) tts.setLanguage(Locale.getDefault())
    }

    suspend fun say(text: String, lang: String, voice: String = "", rate: Float = 1f): Boolean {
        if (!usable() || text.isBlank()) return false
        pick(lang, voice)
        tts.setSpeechRate(rate)
        turn += 1
        val done = CompletableDeferred<Unit>()
        finished = done
        val chunks = text.chunked(TextToSpeech.getMaxSpeechInputLength() - 1)
        chunks.forEachIndexed { n, chunk ->
            val id = if (n == chunks.lastIndex) "last-$turn" else "part-$turn-$n"
            val queued = tts.speak(chunk, if (n == 0) TextToSpeech.QUEUE_FLUSH else TextToSpeech.QUEUE_ADD, null, id)
            if (queued == TextToSpeech.ERROR) done.complete(Unit)
        }
        try {
            done.await()
        } finally {
            if (done.isActive) tts.stop()
        }
        return true
    }

    val audible: Boolean get() = runCatching { tts.isSpeaking }.getOrDefault(false)

    fun stop() {
        tts.stop()
        finished?.complete(Unit)
    }

    fun close() {
        stop()
        tts.shutdown()
    }
}
