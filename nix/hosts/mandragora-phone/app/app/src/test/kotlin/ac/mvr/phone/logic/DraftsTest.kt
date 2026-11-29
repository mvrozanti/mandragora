package ac.mvr.phone.logic

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class DraftsTest {

    private fun text(words: String) = Draft<String>(words)

    @Test
    fun eachSessionKeepsItsOwnBox() {
        val drafts = Drafts<String>()
        assertEquals(Draft<String>(), drafts.show("a", text("")))
        assertEquals(Draft<String>(), drafts.show("b", text("for a")))
        assertEquals(text("for a"), drafts.show("a", text("for b")))
        assertEquals(text("for b"), drafts.show("b", text("for a")))
    }

    @Test
    fun showingTheSameSessionKeepsTheBox() {
        val drafts = Drafts<String>()
        drafts.show("a", text(""))
        assertEquals(text("half"), drafts.show("a", text("half")))
    }

    @Test
    fun anEmptyBoxLeavesNothingBehind() {
        val drafts = Drafts<String>()
        drafts.show("a", text(""))
        drafts.show("b", text("  "))
        assertTrue(drafts.show("a", text("")).empty)
    }

    @Test
    fun anUploadLandsInTheBoxItWasPickedFor() {
        val drafts = Drafts<String>()
        drafts.show("a", text(""))
        drafts.show("b", text(""))
        assertNull(drafts.add("a", "pic", text("typed in b")))
        assertEquals(listOf("pic"), drafts.show("a", text("typed in b")).files)
        assertEquals(Draft("", listOf("doc")), drafts.add("a", "doc", Draft()))
    }

    @Test
    fun aRefusedMessageGoesBackToItsOwnSession() {
        val drafts = Drafts<String>()
        drafts.show("a", text(""))
        drafts.show("b", text("later in a"))
        assertNull(drafts.putBack("a", "first", listOf("pic"), text("in b")))
        assertEquals(Draft("first\n\nlater in a", listOf("pic")), drafts.show("a", text("in b")))
        assertEquals(Draft("again\n\nnow", listOf("x", "y")), drafts.putBack("a", "again", listOf("x"), Draft("now", listOf("y", "x"))))
    }

    @Test
    fun aShareJoinsTheSessionPickedForItOnce() {
        val drafts = Drafts<String>()
        drafts.show("a", text("mine"))
        drafts.receive("a link")
        assertNull(drafts.add(SHARED_DRAFT, "pic", text("mine")))
        assertTrue(drafts.uploading().not())
        drafts.count(SHARED_DRAFT, 1)
        assertTrue(drafts.uploading())
        assertEquals(Draft("a link", listOf("pic")), drafts.show("b", text("mine")))
        assertEquals(Draft("a link", listOf("pic", "late")), drafts.add(SHARED_DRAFT, "late", Draft("a link", listOf("pic"))))
        drafts.count(SHARED_DRAFT, -1)
        assertFalse(drafts.uploading())
        assertEquals(text("mine"), drafts.show("a", text("")))
    }

    @Test
    fun aShareInTheOpenSessionStillJoinsIt() {
        val drafts = Drafts<String>()
        drafts.show("a", text("mine"))
        drafts.receive("words")
        assertEquals(text("mine\nwords"), drafts.show("a", text("mine")))
        assertEquals(text("mine"), drafts.show("a", text("mine")))
    }

    @Test
    fun aNewSessionKeepsItsBoxOnceCreated() {
        val drafts = Drafts<String>()
        drafts.show(NEW_DRAFT, text(""))
        drafts.rename(NEW_DRAFT, "s1")
        assertEquals("s1", drafts.shown)
        drafts.show("a", text("next one"))
        assertEquals(text("next one"), drafts.show("s1", text("")))
        assertEquals(Draft<String>(), drafts.show(NEW_DRAFT, text("")))
    }

    @Test
    fun uploadsCountOnlyForTheShownBox() {
        val drafts = Drafts<String>()
        drafts.show("a", text(""))
        drafts.count("a", 1)
        drafts.count("a", 1)
        assertTrue(drafts.uploading())
        drafts.show("b", text(""))
        assertFalse(drafts.uploading())
        drafts.show("a", text(""))
        drafts.count("a", -1)
        assertTrue(drafts.uploading())
        drafts.count("a", -1)
        assertFalse(drafts.uploading())
    }
}
