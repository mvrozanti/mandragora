package ac.mvr.phone.logic

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class PublicKeysTest {

    @Test
    fun aHiddenKeyShowsAFixedRowOfDotsThatSaysNothingAboutItsLength() {
        assertEquals("•".repeat(KEY_MASK_LENGTH), shownKey("zpub6r" + "x".repeat(105), hidden = true))
        assertEquals("•".repeat(KEY_MASK_LENGTH), shownKey("0x" + "ab".repeat(20), hidden = true))
    }

    @Test
    fun aShownKeyIsWhole() {
        val key = "Zpub74" + "y".repeat(105)
        assertEquals(key, shownKey(key, hidden = false))
    }

    @Test
    fun onlyTheEvmEntryIsAnAddress() {
        assertTrue(isAddress("EVM address"))
        assertFalse(isAddress("single-sig zpub"))
        assertFalse(isAddress("multisig cosigner Zpub"))
    }
}
