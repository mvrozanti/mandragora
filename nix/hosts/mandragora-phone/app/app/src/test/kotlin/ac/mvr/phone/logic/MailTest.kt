package ac.mvr.phone.logic

import ac.mvr.phone.net.MailFolder
import ac.mvr.phone.net.MailMessage
import ac.mvr.phone.net.MailState
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.ZoneOffset

class MailTest {
    private val selected = setOf("INBOX", "Sent")
    private val day = 86_400.0

    private fun state(
        folders: List<MailFolder> = listOf(MailFolder("INBOX", 2), MailFolder("Sent", 1)),
        messages: List<MailMessage> = emptyList(),
    ) = MailState(folders = folders, messages = messages)

    @Test
    fun countsUnreadAcrossSelectedOrAllFolders() {
        assertEquals(3, state().countUnread(selected))
        assertEquals(2, state().countUnread(setOf("INBOX")))
        assertEquals(0, state().countUnread(setOf("Gone")))
        assertEquals(3, state().countUnread(emptySet()))
    }

    @Test
    fun keepsOnlyTheSelectedFoldersThatExist() {
        assertEquals(listOf("INBOX", "Sent"), state().selectedFolders(selected).map { it.name })
        assertEquals(listOf("INBOX", "Sent"), state().selectedFolders(emptySet()).map { it.name })
    }

    @Test
    fun hidesMessagesOutsideTheSelectedFolders() {
        val messages = listOf(
            MailMessage(id = "a", folder = "INBOX"),
            MailMessage(id = "b", folder = "Sent"),
        )
        assertEquals(listOf("a", "b"), state(messages = messages).visibleMessages(selected).map { it.id })
        assertEquals(listOf("a", "b"), state(messages = messages).visibleMessages(emptySet()).map { it.id })
    }

    @Test
    fun prefixesReOnce() {
        assertEquals("Re: hello", replySubject("hello"))
        assertEquals("Re: hello", replySubject("Re: hello"))
        assertEquals("Re: hello", replySubject("re: hello"))
        assertEquals("Re: hello", replySubject("  hello  "))
    }

    @Test
    fun quotesEachLineAndNamesTheSender() {
        val quoted = quoteText("Ana <ana@x.com>", "line one\nline two")
        assertTrue(quoted.startsWith("On this message, Ana <ana@x.com> wrote:"))
        assertTrue(quoted.contains("> line one"))
        assertTrue(quoted.contains("> line two"))
    }

    @Test
    fun quotesEvenWhenTheSenderIsBlank() {
        assertTrue(quoteText(" ", "body").startsWith("On this message, the sender wrote:"))
    }

    @Test
    fun putsUnreadFirstThenTheRestByNewestDay() {
        val base = 1_797_800_000.0
        val messages = listOf(
            MailMessage(id = "old-read", folder = "INBOX", date = base - 3 * day, unread = false),
            MailMessage(id = "new-unread", folder = "INBOX", date = base, unread = true),
            MailMessage(id = "new-read", folder = "Sent", date = base - day, unread = false),
        )
        val rows = mailRows(messages, ZoneOffset.UTC)
        assertEquals(listOf("new-unread"), rows.unread.map { it.id })
        assertEquals(listOf("new-read", "old-read"), rows.days.flatMap { it.second }.map { it.id })
        assertEquals(2, rows.days.size)
    }
}
