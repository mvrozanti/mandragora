package ac.mvr.phone.logic

import java.util.Locale

data class VoiceOption(val name: String, val tag: String, val network: Boolean, val installed: Boolean, val quality: Int)

val TALK_RATES = listOf(0.8f, 1f, 1.2f, 1.5f)
private val HOME = mapOf("pt" to "pt-BR", "en" to "en-US")

fun speechLocale(lang: String): Locale = when (lang) {
    "pt" -> Locale.forLanguageTag("pt-BR")
    "en" -> Locale.US
    else -> Locale.forLanguageTag(lang)
}

fun rateLabel(rate: Float): String = (if (rate % 1f == 0f) rate.toInt().toString() else rate.toString()) + "×"

fun previewLine(lang: String): String =
    if (lang == "en") "Hi! This is how I will answer you in voice mode." else "Oi! É assim que eu vou te responder no modo voz."

// Some engines name a voice's locale with three-letter codes ("por-BRA");
// Whisper names languages with two, so everything is compared in two.
fun voiceTag(locale: Locale): String {
    val language = if (locale.language.length == 3) Locale.getISOLanguages().firstOrNull { Locale(it).isO3Language == locale.language } else null
    val country = if (locale.country.length == 3) Locale.getISOCountries().firstOrNull { Locale("", it).isO3Country == locale.country } else null
    return listOf(language ?: locale.language, country ?: locale.country).filter { it.isNotEmpty() }.joinToString("-")
}

private val PAIRED = Regex("-(local|network)$", RegexOption.IGNORE_CASE)

// The installed voices for one of the two languages voice mode speaks: the
// home country's first (Brazil, the US), then the ones that work offline,
// then the engine's best rated. Google lists each voice twice, "-local" and
// "-network", and names its default "<locale>-language"; both are the same
// sound again, so only the offline copy is kept and the alias is left to the
// "default" row.
fun voicesFor(lang: String, all: List<VoiceOption>): List<VoiceOption> =
    all.filter { it.installed && it.tag.substringBefore('-').equals(lang, ignoreCase = true) && !it.name.endsWith("-language", ignoreCase = true) }
        .sortedWith(compareBy<VoiceOption>({ !it.tag.equals(HOME[lang], ignoreCase = true) }, { it.network }, { -it.quality }, { it.name }))
        .distinctBy { it.name.replace(PAIRED, "").lowercase() }

fun voiceDetail(option: VoiceOption, mixed: Boolean): String =
    listOfNotNull(option.tag.takeIf { mixed }, "needs internet".takeIf { option.network }).joinToString(" · ")
