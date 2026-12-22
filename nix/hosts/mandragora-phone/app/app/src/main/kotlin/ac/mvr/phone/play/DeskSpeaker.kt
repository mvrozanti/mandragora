package ac.mvr.phone.play

import ac.mvr.phone.logic.Pcm
import ac.mvr.phone.logic.pcmOf
import ac.mvr.phone.net.SttClient
import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioTrack
import android.media.PlaybackParams
import android.os.SystemClock
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.selects.select
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import java.io.IOException

private const val WRITE_BYTES = 16 * 1024
private const val TRACK_BYTES = 64 * 1024
private const val TAIL_MS = 2_000L

private val SPEECH: AudioAttributes = AudioAttributes.Builder()
    .setUsage(AudioAttributes.USAGE_ASSISTANT)
    .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
    .build()

// How far a reply got: the pieces fully played, and why it stopped early.
class Spoken(val played: Int, val error: Exception?)

// The desktop's voice: each piece of the reply is fetched while the one before
// it plays, so after the first piece there is no wait between sentences.
class DeskSpeaker(private val client: SttClient) {
    @Volatile private var track: AudioTrack? = null

    @Volatile var halted = false
        private set

    @Volatile private var hush = CompletableDeferred<Unit>()

    // Whether the voice is sounding now, rather than waiting for its next piece.
    val audible: Boolean get() = track != null

    // A piece that takes longer than [patienceMs] counts as a failure, so a slow
    // desktop is not minutes of silence.
    suspend fun say(chunks: List<String>, lang: String, voice: String, rate: Float, patienceMs: Long): Spoken {
        halted = false
        hush = CompletableDeferred()
        var played = 0
        return try {
            coroutineScope {
                val ready = Channel<ByteArray>(capacity = 1)
                val fetching = launch {
                    for (chunk in chunks) {
                        ready.send(withTimeoutOrNull(patienceMs) { client.speak(chunk, voice, lang) } ?: throw IOException("the desktop voice took too long"))
                    }
                    ready.close()
                }
                var wav = next(ready)
                while (wav != null) {
                    play(wav, rate)
                    played += 1
                    wav = next(ready)
                }
                fetching.cancel()
            }
            Spoken(played, null)
        } catch (err: CancellationException) {
            throw err
        } catch (err: IOException) {
            Spoken(played, err)
        } catch (err: IllegalStateException) {
            Spoken(played, err)
        }
    }

    // A stop while the next piece is still being made must not wait for it.
    private suspend fun next(ready: Channel<ByteArray>): ByteArray? = if (halted) null else select {
        ready.onReceiveCatching { it.getOrNull() }
        hush.onAwait { null }
    }

    private suspend fun play(wav: ByteArray, rate: Float) = withContext(Dispatchers.IO) {
        val pcm = pcmOf(wav) ?: throw IOException("the desktop voice sent audio the phone cannot play")
        val made = build(pcm)
        track = made
        try {
            if (rate != 1f) made.playbackParams = PlaybackParams().setSpeed(rate).setPitch(1f)
            made.play()
            var at = pcm.start
            while (at < pcm.end && !halted) {
                ensureActive()
                val wrote = made.write(wav, at, minOf(WRITE_BYTES, pcm.end - at))
                if (wrote < 0) throw IOException("the phone's audio refused the desktop voice ($wrote)")
                at += wrote
            }
            val until = SystemClock.elapsedRealtime() + (pcm.frames * 1000L / pcm.rate / rate).toLong() + TAIL_MS
            while (!halted && made.playbackHeadPosition < pcm.frames && SystemClock.elapsedRealtime() < until) {
                ensureActive()
                delay(30)
            }
        } finally {
            track = null
            runCatching { made.stop() }
            made.release()
        }
    }

    private fun build(pcm: Pcm): AudioTrack {
        val mask = if (pcm.channels == 1) AudioFormat.CHANNEL_OUT_MONO else AudioFormat.CHANNEL_OUT_STEREO
        val format = AudioFormat.Builder().setSampleRate(pcm.rate).setEncoding(AudioFormat.ENCODING_PCM_16BIT).setChannelMask(mask).build()
        val least = AudioTrack.getMinBufferSize(pcm.rate, mask, AudioFormat.ENCODING_PCM_16BIT)
        return AudioTrack.Builder()
            .setAudioAttributes(SPEECH)
            .setAudioFormat(format)
            .setTransferMode(AudioTrack.MODE_STREAM)
            .setBufferSizeInBytes(maxOf(least, TRACK_BYTES))
            .build()
    }

    // Cuts the voice off mid-word; say() returns with what was played so far.
    fun stop() {
        halted = true
        hush.complete(Unit)
        track?.let { runCatching { it.pause(); it.flush() } }
    }
}
