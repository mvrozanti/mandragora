package ac.mvr.phone.logic

private val ORDINALS = listOf(
    setOf("1", "um", "uma", "primeira", "primeiro", "first", "one"),
    setOf("2", "dois", "duas", "segunda", "segundo", "second", "two"),
    setOf("3", "tres", "terceira", "terceiro", "third", "three"),
    setOf("4", "quatro", "quarta", "quarto", "fourth", "four"),
    setOf("5", "cinco", "quinta", "quinto", "fifth", "five"),
    setOf("6", "seis", "sexta", "sexto", "sixth", "six"),
)
private val OPTION_WORDS = setOf("opcao", "option", "numero", "number", "a", "o", "the")
private val YES = setOf("sim", "yes", "pode", "claro", "ok", "okay", "manda", "isso", "yeah", "yep", "sure", "beleza", "aprovo", "approve")
private val NO = setOf("nao", "no", "nope", "negativo")
private val CANCEL = setOf("cancela", "cancelar", "cancel", "esquece", "deixa", "stop")
private val YES_LABEL = Regex("^(yes|sim|allow|approve|submit)\\b")
private val NO_LABEL = Regex("^(no|nao|deny|reject)\\b")
private const val SHORT_ANSWER_WORDS = 4

sealed interface Pick {
    data class Option(val index: Int) : Pick
    data object Cancel : Pick
    data object Unknown : Pick
}

private fun ordinal(words: List<String>, count: Int): Int? {
    val rest = words.filterNot { it in OPTION_WORDS }
    if (rest.size != 1) return null
    return ORDINALS.indexOfFirst { rest[0] in it }.takeIf { it in 0 until count }
}

private fun byLabel(said: String, labels: List<String>): Int? =
    labels.map { plain(choiceOf(it).label) }
        .withIndex()
        .filter { (_, label) -> label.isNotEmpty() && (said == label || " $said ".contains(" $label ")) }
        .maxByOrNull { it.value.length }?.index

private fun yesNo(words: List<String>, labels: List<String>): Pick? {
    val first = words.firstOrNull().orEmpty()
    val pattern = when (first) {
        in YES -> YES_LABEL
        in NO -> NO_LABEL
        else -> null
    }
    val found = pattern?.let { p -> labels.indexOfFirst { p.containsMatchIn(plain(it)) } } ?: -1
    return when {
        found >= 0 -> Pick.Option(found)
        first in NO -> Pick.Cancel
        else -> null
    }
}

// Turns an answer spoken to a dialog into one of its options: a number or an
// ordinal ("a segunda", "option two"), the option's own words, yes or no for
// the options that start with them, or a cancel. Anything else is Unknown, so
// the caller asks again instead of guessing.
fun pickSpoken(spoken: String, labels: List<String>): Pick {
    val said = plain(spoken)
    val words = said.split(' ').filter { it.isNotEmpty() }
    val short = words.size <= SHORT_ANSWER_WORDS
    val ordinal = if (short) ordinal(words, labels.size) else null
    return when {
        ordinal != null -> Pick.Option(ordinal)
        short && words.any { it in CANCEL } -> Pick.Cancel
        else -> byLabel(said, labels)?.let { Pick.Option(it) } ?: (if (short) yesNo(words, labels) else null) ?: Pick.Unknown
    }
}

private const val SPOKEN_LIMIT = 1_200
private val FENCE = Regex("```[\\s\\S]*?(```|$)")
// The attention markers a reply wraps each sentence in; the screen draws them
// as colour, the voice must not read them.
private val MARKER = Regex("⟦[nracdwu]:|⟧")
private val LINK = Regex("\\[([^\\]]+)]\\([^)]*\\)")
private val URL = Regex("https?://\\S+")
private val INLINE_CODE = Regex("`([^`]*)`")
private val EMPHASIS = Regex("(\\*\\*|__|~~)")
private val STAR = Regex("(?<![\\p{L}\\p{N}])\\*(?=\\S)|(?<=\\S)\\*(?![\\p{L}\\p{N}])")
private val HEADING = Regex("^#{1,6}\\s+")
private val BULLET = Regex("^\\s*[-*+•]\\s+")
private val ARROW = Regex("\\s*(→|->|=>)\\s*")
private val ENDS_SENTENCE = Regex("[.!?:;,]$")

// Markdown read aloud is noise: code, tables and addresses are left on the
// screen, and each line becomes its own sentence so the voice pauses between
// list items instead of running them together.
fun speakable(markdown: String, restOnScreen: String): String {
    val lines = markdown.replace(MARKER, "").replace(FENCE, "\n").lines()
        .map { it.trim() }
        .filterNot { it.startsWith("|") || it.isEmpty() }
        .map { line ->
            line.replace(HEADING, "").replace(BULLET, "").replace(LINK, "$1").replace(URL, "")
                .replace(INLINE_CODE, "$1").replace(EMPHASIS, "").replace(STAR, "").replace(ARROW, ", ").trim()
        }
        .filter { it.isNotEmpty() }
    val joined = lines.joinToString(" ") { if (ENDS_SENTENCE.containsMatchIn(it)) it else "$it." }
    if (joined.length <= SPOKEN_LIMIT) return joined
    val cut = joined.lastIndexOfAny(charArrayOf('.', '!', '?'), SPOKEN_LIMIT).takeIf { it > 0 } ?: SPOKEN_LIMIT
    return joined.substring(0, cut + 1).trim() + " " + restOnScreen
}

class Phrases(val lang: String) {
    private val pt = lang != "en"
    val lookAtScreen = if (pt) "Preciso de você na tela." else "I need you on the screen."
    val didNotGet = if (pt) "Não entendi. Diga o número da opção." else "I didn't catch that. Say the option's number."
    val done = if (pt) "Pronto." else "Done."
    val restOnScreen = if (pt) "O resto está na tela." else "The rest is on the screen."
    val submit = if (pt) "Enviar as respostas?" else "Submit the answers?"
    val permission = if (pt) "Claude pede permissão para" else "Claude asks permission for"
    val recommended = if (pt) "recomendada" else "recommended"

    fun option(n: Int, label: String, recommended: Boolean): String =
        (if (pt) "Opção $n: " else "Option $n: ") + label + (if (recommended) ", ${this.recommended}." else ".")
}

// What is said for a dialog: its question, then each option by number.
fun askAloud(question: String, labels: List<String>, phrases: Phrases): String {
    val options = labels.mapIndexed { n, raw -> choiceOf(raw).let { phrases.option(n + 1, it.label, it.recommended) } }
    val head = question.trim().let { if (it.isEmpty() || ENDS_SENTENCE.containsMatchIn(it)) it else "$it." }
    return (listOf(head) + options).filter { it.isNotEmpty() }.joinToString(" ")
}
