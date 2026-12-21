package ac.mvr.phone.logic

import ac.mvr.phone.net.CodeEntry
import java.text.Normalizer
import kotlin.math.pow

const val VOICE_LINE = "Spoken in voice mode: answer in one to three short sentences meant to be heard, " +
    "with no code, lists, tables or markdown, in the language I spoke."

fun spokenPrompt(text: String): String = text.trim() + "\n" + VOICE_LINE

fun voiceLine(line: String): Boolean = line.trim() == VOICE_LINE

enum class Heard { LISTENING, SPOKE, NOTHING }

private const val MIN_LOUD = 900.0
private const val LOUD_OVER_FLOOR = 3.0
private const val MIN_SPEECH_MS = 250L
private const val LONGEST_STEP_MS = 500L
private const val FLOOR_WINDOW_MS = 10_000L

// The room's own noise: the quietest sample of the last few seconds. A voice
// pauses for breath often enough never to become the floor, while a fan or a
// street that starts mid-turn does within the window, so a noise that stays
// cannot hold a turn open.
class NoiseFloor(private val windowMs: Long = FLOOR_WINDOW_MS) {
    private val samples = ArrayDeque<Pair<Long, Int>>()

    var level = -1.0
        private set

    fun feed(sample: Int, now: Long) {
        while (samples.isNotEmpty() && (samples.last().second >= sample)) samples.removeLast()
        samples.addLast(now to sample)
        while (now - samples.first().first > windowMs) samples.removeFirst()
        level = samples.first().second.toDouble()
    }

    fun loud(sample: Int): Boolean = level >= 0 && sample >= maxOf(MIN_LOUD, level * LOUD_OVER_FLOOR)
}

// Decides from the microphone's peak level, sampled about every 100 ms, when
// the operator has finished his turn. Only a long pause ends it: he thinks
// aloud in long turns, and a pause to think must not send half a sentence.
// There is no cap on how long he talks; the button sends at once.
class EndOfSpeech(
    private val quietMs: Long = END_OF_TURN_MS,
    private val giveUpMs: Long = 120_000,
) {
    private var start = -1L
    private var last = -1L
    private val floor = NoiseFloor()
    private var loudFor = 0L
    private var lastLoud = -1L

    val speaking: Boolean get() = loudFor >= MIN_SPEECH_MS

    val room: Double get() = floor.level

    // He is already talking: the turn began by talking over the voice.
    fun spokeAt(now: Long, room: Double) {
        start = now
        last = now
        loudFor = MIN_SPEECH_MS
        lastLoud = now
        if (room >= 0) floor.feed(room.toInt(), now)
    }

    fun feed(level: Int, now: Long): Heard {
        if (start < 0) {
            start = now
            last = now
        }
        val step = (now - last).coerceIn(0, LONGEST_STEP_MS)
        last = now
        if (floor.loud(level)) {
            loudFor += step
            lastLoud = now
        }
        floor.feed(level, now)
        return verdict(now)
    }

    private fun verdict(now: Long): Heard = when {
        speaking && now - lastLoud >= quietMs -> Heard.SPOKE
        !speaking && now - start >= giveUpMs -> Heard.NOTHING
        else -> Heard.LISTENING
    }
}

const val END_OF_TURN_MS = 4_500L

private const val ECHO_OVER = 2.5
private const val ECHO_HALF_LIFE_MS = 3_000.0
private const val ECHO_WAIT_MS = 600L
private const val ECHO_LEARN_MS = 700L
private const val ECHO_TAIL_MS = 600L
private const val BARGE_WINDOW_MS = 300L
private const val BARGE_LOUD_MS = 200L

// Decides, while a reply is spoken, that the operator is talking over it. The
// microphone hears the reply too (what the phone's echo cancelling leaves of
// it), so while the voice sounds the bar is set by the loudest the reply has
// been heard lately. That is learnt at the start of each stretch of sound,
// from when the echo first reaches the microphone (it lags the playback by
// up to a few hundred ms), and held for a moment after the sound stops. About
// 200 ms of voice above the bar, within 300 ms, is him.
class BargeIn {
    private val floor = NoiseFloor()
    private var echo = 0.0
    private var last = -1L
    private var soundSince = -1L
    private var heardSince = -1L
    private var quietSince = -1L
    private val loudTicks = ArrayDeque<Pair<Long, Long>>()

    var onset = -1L
        private set

    val room: Double get() = floor.level

    fun feed(level: Int, now: Long, audible: Boolean): Boolean {
        val step = if (last < 0) 0L else (now - last).coerceIn(0, LONGEST_STEP_MS)
        last = now
        echo *= 0.5.pow(step / ECHO_HALF_LIFE_MS)
        follow(audible, now)
        val echoing = soundSince >= 0
        val learning = echoing && learning(level, now)
        val loud = !learning && floor.loud(level) && (!echoing || level >= echo * ECHO_OVER)
        if (loud) {
            loudTicks.addLast(now to step)
        } else {
            if (echoing) echo = maxOf(echo, level.toDouble())
            floor.feed(level, now)
        }
        while (loudTicks.isNotEmpty() && now - loudTicks.first().first > BARGE_WINDOW_MS) loudTicks.removeFirst()
        if (loudTicks.sumOf { it.second } >= BARGE_LOUD_MS && onset < 0) onset = loudTicks.first().first
        return onset >= 0
    }

    // The echo is first heard when the microphone gets loud, or after the
    // longest it could lag; it is learnt for a while from then.
    private fun learning(level: Int, now: Long): Boolean {
        val heard = floor.loud(level) || now - soundSince >= ECHO_WAIT_MS
        if (heardSince < 0 && heard) heardSince = now
        return heardSince < 0 || now - heardSince < ECHO_LEARN_MS
    }

    private fun follow(audible: Boolean, now: Long) {
        if (audible) {
            if (soundSince < 0) {
                soundSince = now
                heardSince = -1L
            }
            quietSince = -1L
        } else if (soundSince >= 0) {
            if (quietSince < 0) quietSince = now
            if (now - quietSince >= ECHO_TAIL_MS) soundSince = -1L
        }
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

// What he says to make the voice stop; said alone it is not a turn either.
private val HUSH = setOf(
    "cala a boca", "cala boca", "cala", "para", "pare", "chega", "espera", "pera", "perai", "silencio", "fica quieto",
    "stop", "shut up", "wait", "quiet", "be quiet", "enough",
)

fun hushOnly(text: String): Boolean = plain(text) in HUSH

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
