package ac.mvr.phone.logic

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.ByteArrayOutputStream

class SpeechTest {

    @Test
    fun theFirstPieceIsShortSoTheVoiceStartsSoon() {
        val text = "Pronto, achei o problema. Era uma variável de ambiente faltando no serviço, então ele caía ao subir. " +
            "Já corrigi e testei de novo. Agora ele sobe normal e responde rápido. Quer que eu faça o commit agora?"
        val chunks = speechChunks(text)
        assertEquals("Pronto, achei o problema.", chunks.first().substringBefore(" Era"))
        assertTrue(chunks.first().length <= SPEECH_FIRST_CHARS)
        assertTrue(chunks.drop(1).all { it.length <= SPEECH_CHUNK_CHARS })
        assertEquals(text, chunks.joinToString(" "))
    }

    @Test
    fun linesAndLongSentencesAreCutWithoutLosingWords() {
        val long = (1..80).joinToString(", ") { "item $it" } + "."
        val chunks = speechChunks("Lista:\n$long\nFim!")
        assertTrue(chunks.all { it.length <= SPEECH_CHUNK_CHARS })
        assertEquals("Lista: $long Fim!".split(Regex("\\s+")), chunks.joinToString(" ").split(Regex("\\s+")))
        assertEquals(emptyList<String>(), speechChunks("  \n "))
    }

    @Test
    fun aFailureSaysWhatTheDesktopSaid() {
        val busy = "503 /api/stt/speak: {\"detail\":\"gpu busy: GPU held by atlas-search (pid=7), ~2085s remaining\"}"
        assertEquals("the desktop's GPU is busy with atlas-search, about 35 min more", speechFailure(busy))
        assertEquals("the desktop's GPU is busy with forza.exe (unmanaged)", speechFailure("{\"detail\":\"gpu busy: GPU held by forza.exe (unmanaged) (pid=9)\"}"))
        assertEquals("unknown voice 'x'", speechFailure("400 /api/stt/speak: {\"detail\":\"unknown voice 'x'\"}"))
        assertEquals("desktop unreachable", speechFailure("desktop unreachable"))
        assertEquals("no answer from the desktop", speechFailure(null))
    }

    private fun wav(format: Int = 1, bits: Int = 16, samples: Int = 4, extra: Boolean = true): ByteArray {
        val out = ByteArrayOutputStream()
        fun le(value: Int, size: Int) = repeat(size) { out.write((value shr (8 * it)) and 0xff) }
        out.write("RIFF".toByteArray())
        le(0, 4)
        out.write("WAVE".toByteArray())
        out.write("fmt ".toByteArray())
        le(16, 4)
        le(format, 2)
        le(1, 2)
        le(24_000, 4)
        le(48_000, 4)
        le(2, 2)
        le(bits, 2)
        if (extra) {
            out.write("LIST".toByteArray())
            le(3, 4)
            out.write(byteArrayOf(1, 2, 3, 0))
        }
        out.write("data".toByteArray())
        le(samples * 2, 4)
        repeat(samples * 2) { out.write(it) }
        return out.toByteArray()
    }

    @Test
    fun pcmIsFoundPastOtherChunks() {
        val bytes = wav()
        val pcm = pcmOf(bytes)
        assertNotNull(pcm)
        pcm!!
        assertEquals(24_000, pcm.rate)
        assertEquals(1, pcm.channels)
        assertEquals(4, pcm.frames)
        assertEquals(bytes.size, pcm.end)
        assertEquals(bytes.size - 8, pcm.start)
    }

    @Test
    fun onlySixteenBitPcmPlays() {
        assertNull(pcmOf(wav(format = 3)))
        assertNull(pcmOf(wav(bits = 24)))
        assertNull(pcmOf("{\"detail\":\"gpu busy\"}".toByteArray()))
        assertNull(pcmOf(ByteArray(0)))
        val cut = wav(extra = false).copyOf(44 + 3)
        assertEquals(cut.size, pcmOf(cut)!!.end)
    }
}
