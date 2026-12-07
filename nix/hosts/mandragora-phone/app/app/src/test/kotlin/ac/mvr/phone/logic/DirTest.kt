package ac.mvr.phone.logic

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class DirTest {

    @Test
    fun emptyQueryMatchesEverything() {
        assertTrue(dirMatches("/home/m/Projects/kiosk", ""))
        assertTrue(dirMatches("anything", "   "))
    }

    @Test
    fun matchesAsCharacterSubsequence() {
        assertTrue(dirMatches("~/Projects/kiosk", "kio"))
        assertTrue(dirMatches("~/Projects/kiosk", "pk"))
        assertTrue(dirMatches("~/Projects/mandragora", "md"))
        assertFalse(dirMatches("~/Projects/kiosk", "kisok"))
        assertFalse(dirMatches("~/Projects/kiosk", "xyz"))
    }

    @Test
    fun isCaseInsensitiveForLowercaseQueries() {
        assertTrue(dirMatches("/home/m/Projects/Kiosk", "kiosk"))
        assertFalse(dirMatches("/home/m/Projects/Kiosk", "KIOSK"))
    }

    @Test
    fun everyTermMustMatch() {
        assertTrue(dirMatches("~/Projects/mandragora", "proj man"))
        assertFalse(dirMatches("~/Projects/mandragora", "proj zzz"))
    }

    @Test
    fun tildeShortensTheHome() {
        assertEquals("~", tilde("/home/m", "/home/m"))
        assertEquals("~/Projects", tilde("/home/m/Projects", "/home/m"))
        assertEquals("/elsewhere", tilde("/elsewhere", "/home/m"))
    }
}
