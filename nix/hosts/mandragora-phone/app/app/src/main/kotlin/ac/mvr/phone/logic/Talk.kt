package ac.mvr.phone.logic

import ac.mvr.phone.net.CodeEntry
import java.text.Normalizer

const val VOICE_LINE = "Spoken in voice mode: answer in one to three short sentences meant to be heard, " +
    "with no code, lists, tables or markdown, in the language I spoke."

fun spokenPrompt(text: String): String = text.trim() + "\n" + VOICE_LINE

fun voiceLine(line: String): Boolean = line.trim() == VOICE_LINE

enum class Heard { LISTENING, SPOKE, NOTHING }

private const val MIN_LOUD = 900.0
private const val LOUD_OVER_FLOOR = 3.0
private const val FLOOR_RISE = 0.05
private const val MIN_SPEECH_MS = 250L
private const val LONGEST_STEP_MS = 500L

// Decides from the microphone's peak level, sampled about every 100 ms, when
// the operator has finished a sentence. The floor follows the room's own noise
// downward at once and upward only on quiet samples, so a fan or a street
// raises it while a voice never does.
class EndOfSpeech(
    private val quietMs: Long = 1_500,
    private val giveUpMs: Long = 120_000,
    private val longestMs: Long = 120_000,
) {
    private var start = -1L
    private var last = -1L
    private var floor = -1.0
    private var loudFor = 0L
    private var lastLoud = -1L

    val speaking: Boolean get() = loudFor >= MIN_SPEECH_MS

    fun feed(level: Int, now: Long): Heard {
        if (start < 0) {
            start = now
            last = now
        }
        val step = (now - last).coerceIn(0, LONGEST_STEP_MS)
        last = now
        val loud = floor >= 0 && level >= maxOf(MIN_LOUD, floor * LOUD_OVER_FLOOR)
        if (loud) {
            loudFor += step
            lastLoud = now
        } else {
            floor = if (floor < 0 || level < floor) level.toDouble() else floor + (level - floor) * FLOOR_RISE
        }
        return verdict(now)
    }

    private fun verdict(now: Long): Heard = when {
        speaking && now - lastLoud >= quietMs -> Heard.SPOKE
        speaking && now - start >= longestMs -> Heard.SPOKE
        !speaking && now - start >= giveUpMs -> Heard.NOTHING
        else -> Heard.LISTENING
    }
}

fun plain(text: String): String =
    Normalizer.normalize(text.lowercase(), Normalizer.Form.NFD)
        .replace(Regex("\\p{M}+"), "")
        .replace(Regex("[^\\p{L}\\p{N}\\s]"), " ")
        .replace(Regex("\\s+"), " ")
        .trim()

// What Whisper writes when it hears a breath, a room or nothing at all; none
// of it is worth a turn of the session.
private val NOISE = setOf(
    "", "obrigado", "obrigada", "tchau", "you", "thank you", "thanks", "thanks for watching", "thank you for watching",
    "legendas pela comunidade amara org", "subtitles by the amara org community", "music", "musica", "silence",
)

fun whisperNoise(text: String): Boolean = plain(text) in NOISE

// The reply to speak: the last assistant message with words in it, after the
// newest prompt, and only once that prompt is one the phone had not seen when
// it spoke. Narration between tool calls is passed over; the final words are
// the answer.
fun replyAfter(entries: List<CodeEntry>, seen: Set<String>): String? {
    val opener = entries.indexOfLast { opensTurn(it) }
    if (opener < 0 || entries[opener].info.id in seen) return null
    return entries.drop(opener + 1).lastOrNull { it.info.role == "assistant" && said(it).isNotBlank() }?.let(::said)
}

// A turn is over once the session has been neither busy nor waiting for the
// phone's message for a moment. With words to say that moment is short; a turn
// that ended without any is given longer, since the words may still be on
// their way from the desktop.
fun turnOver(quietForMs: Long, hasReply: Boolean): Boolean =
    quietForMs >= if (hasReply) SETTLE_MS else SETTLE_WITHOUT_REPLY_MS

const val SETTLE_MS = 1_200L
const val SETTLE_WITHOUT_REPLY_MS = 8_000L
