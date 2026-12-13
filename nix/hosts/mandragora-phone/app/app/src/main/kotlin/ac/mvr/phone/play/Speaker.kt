package ac.mvr.phone.play

import android.content.Context
import android.media.AudioAttributes
import android.media.AudioFocusRequest
import android.media.AudioManager
import android.speech.tts.TextToSpeech
import android.speech.tts.UtteranceProgressListener
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.withTimeoutOrNull
import java.util.Locale

private const val READY_MS = 5_000L

// The phone's own text-to-speech engine: instant, offline, and off the GPU the
// desktop's Whisper needs. One utterance at a time; cancelling the caller stops
// the voice mid-word.
class Speaker(context: Context) {
    private val app = context.applicationContext
    private val ready = CompletableDeferred<Boolean>()
    private val tts = TextToSpeech(app) { status -> ready.complete(status == TextToSpeech.SUCCESS) }
    @Volatile private var finished: CompletableDeferred<Unit>? = null

    @Volatile private var turn = 0
    private val attributes = AudioAttributes.Builder()
        .setUsage(AudioAttributes.USAGE_ASSISTANT)
        .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
        .build()
    private val audio = app.getSystemService(AudioManager::class.java)
    private val focus = AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN_TRANSIENT).setAudioAttributes(attributes).build()

    init {
        tts.setAudioAttributes(attributes)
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

    // Holds the phone's audio for the whole conversation, so the app's own
    // music pauses rather than talking over the voice or into the microphone.
    fun hold() {
        audio.requestAudioFocus(focus)
    }

    fun release() {
        audio.abandonAudioFocusRequest(focus)
    }

    private fun locale(lang: String): Locale = when (lang) {
        "pt" -> Locale.forLanguageTag("pt-BR")
        "en" -> Locale.US
        else -> Locale.forLanguageTag(lang)
    }

    suspend fun say(text: String, lang: String): Boolean {
        val usable = withTimeoutOrNull(READY_MS) { ready.await() } == true
        if (!usable || text.isBlank()) return false
        if (tts.setLanguage(locale(lang)) < TextToSpeech.LANG_AVAILABLE) tts.setLanguage(Locale.getDefault())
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

    fun stop() {
        tts.stop()
        finished?.complete(Unit)
    }

    fun close() {
        stop()
        tts.shutdown()
    }
}
