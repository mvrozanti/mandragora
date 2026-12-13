package ac.mvr.phone.logic

import org.junit.Assert.assertEquals
import org.junit.Test
import java.util.Locale

class VoiceOptionTest {

    private fun voice(name: String, tag: String, network: Boolean = false, installed: Boolean = true, quality: Int = 300) =
        VoiceOption(name, tag, network, installed, quality)

    @Test
    fun speedsReadAsMultipliers() {
        assertEquals(listOf("0.8×", "1×", "1.2×", "1.5×"), TALK_RATES.map(::rateLabel))
    }

    @Test
    fun whispersLanguagesMeanTheirHomeCountries() {
        assertEquals("pt-BR", speechLocale("pt").toLanguageTag())
        assertEquals("en-US", speechLocale("en").toLanguageTag())
        assertEquals("es", speechLocale("es").toLanguageTag())
    }

    @Test
    fun thePreviewIsInTheVoicesLanguage() {
        assertEquals("Hi! This is how I will answer you in voice mode.", previewLine("en"))
        assertEquals("Oi! É assim que eu vou te responder no modo voz.", previewLine("pt"))
    }

    @Test
    fun threeLetterLocalesBecomeTwo() {
        assertEquals("pt-BR", voiceTag(Locale("por", "BRA")))
        assertEquals("en-US", voiceTag(Locale.US))
        assertEquals("pt", voiceTag(Locale("pt")))
    }

    @Test
    fun voicesAreTheLanguagesInstalledOnesHomeAndOfflineFirst() {
        val all = listOf(
            voice("pt-pt-a", "pt-PT"),
            voice("pt-br-net", "pt-BR", network = true, quality = 500),
            voice("pt-br-low", "pt-BR", quality = 200),
            voice("pt-br-high", "pt-BR", quality = 400),
            voice("pt-br-missing", "pt-BR", installed = false),
            voice("en-us-a", "en-US"),
        )
        assertEquals(listOf("pt-br-high", "pt-br-low", "pt-br-net", "pt-pt-a"), voicesFor("pt", all).map { it.name })
        assertEquals(listOf("en-us-a"), voicesFor("en", all).map { it.name })
        assertEquals(emptyList<VoiceOption>(), voicesFor("es", all))
    }

    @Test
    fun googlesDuplicatesAndItsDefaultAliasAreDropped() {
        val all = listOf(
            voice("en-US-language", "en-US", quality = 400),
            voice("en-us-x-iob-network", "en-US", network = true, quality = 400),
            voice("en-us-x-iob-local", "en-US", quality = 400),
            voice("en-us-x-tpd-network", "en-US", network = true),
        )
        assertEquals(listOf("en-us-x-iob-local", "en-us-x-tpd-network"), voicesFor("en", all).map { it.name })
    }

    @Test
    fun aVoiceSaysItsCountryOnlyAmongOthersAndWhenItNeedsTheInternet() {
        assertEquals("", voiceDetail(voice("a", "pt-BR"), mixed = false))
        assertEquals("pt-PT", voiceDetail(voice("a", "pt-PT"), mixed = true))
        assertEquals("pt-BR · needs internet", voiceDetail(voice("a", "pt-BR", network = true), mixed = true))
    }
}
