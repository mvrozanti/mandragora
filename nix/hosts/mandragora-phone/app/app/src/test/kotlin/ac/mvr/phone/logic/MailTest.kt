package ac.mvr.phone.logic

import ac.mvr.phone.net.MailFolder
import ac.mvr.phone.net.MailMessage
import ac.mvr.phone.net.MailMessageDetail
import ac.mvr.phone.net.MailState
import org.junit.Assert.assertEquals
import org.junit.Test
import java.time.LocalDate
import java.time.ZoneOffset

class MailTest {
    private val base = 1_797_800_000.0
    private val day = 86_400.0
    private val utc = ZoneOffset.UTC
    private val today: LocalDate = mailDay(base, utc)

    private fun mail(id: String, daysAgo: Double = 0.0, unread: Boolean = false) = MailMessage(id = id, date = base - daysAgo * day, unread = unread)

    private fun ids(messages: List<MailMessage>) = messages.map { it.id }

    @Test
    fun aSenderIsANameWhenItHasOne() {
        assertEquals("Ana Souza", senderName("Ana Souza <ana@example.org>"))
        assertEquals("Souza, Ana", senderName("\"Souza, Ana\" <ana@example.org>"))
        assertEquals("ana@example.org", senderName("<ana@example.org>"))
        assertEquals("ana@example.org", senderName("ana@example.org"))
        assertEquals("(no sender)", senderName(" "))
    }

    @Test
    fun onlyUnreadMailNewerThanTheLastLookIsNews() {
        val before = MailState(messages = listOf(mail("a", 2.0, unread = true), mail("b", 1.0)))
        val after = MailState(messages = listOf(mail("new", unread = true), mail("read elsewhere"), mail("moved in", 3.0, unread = true)) + before.messages)
        assertEquals(listOf("new"), ids(freshMail(before, after)))
        assertEquals(listOf("new"), ids(freshMail(MailState(), MailState(messages = listOf(mail("new", unread = true))))))
        assertEquals(emptyList<String>(), ids(freshMail(null, after)))
        assertEquals(emptyList<String>(), ids(freshMail(before, after.copy(folder = "Junk"))))
    }

    @Test
    fun aFileInAMessageAlwaysHasANameWithAnEnding() {
        assertEquals("clip.mp4", mailFileName("clip.mp4", "video/mp4", "mp4"))
        assertEquals("image001.png", mailFileName("image001", "image/png", "png"))
        assertEquals("image.jpg", mailFileName(" ", "image/jpeg", "jpg"))
        assertEquals("file.pdf", mailFileName("", "application/pdf", "pdf"))
        assertEquals("file", mailFileName("", "application/x-unheard-of", null))
    }

    @Test
    fun replyAllJoinsTheThreadAndDropsTheSender() {
        val message = MailMessageDetail(
            replyTo = "list@example.org",
            to = "Me <mvrozanti@hotmail.com>, Ana <ana@example.org>",
            cc = "Carol <carol@example.org>",
            self = "mvrozanti@hotmail.com",
        )
        assertEquals("list@example.org, Ana <ana@example.org>, Carol <carol@example.org>", replyAllRecipients(message))
    }

    @Test
    fun folderTreeNestsOnTheDotAndAddsUpUnread() {
        val tree = mailFolderTree(listOf(
            MailFolder("INBOX", 1),
            MailFolder("Archive", 2),
            MailFolder("Archive.3AM", 3),
            MailFolder("Archive.Itaú", 4),
            MailFolder("Investimentos.binance", 5),
        ))
        assertEquals(listOf("Archive", "INBOX", "Investimentos"), tree.map { it.name })
        val archive = tree.first { it.name == "Archive" }
        assertEquals(9, archive.unread)
        assertEquals(true, archive.isFolder)
        assertEquals(listOf("3AM", "Itaú"), archive.children.map { it.name })
        val inv = tree.first { it.name == "Investimentos" }
        assertEquals(false, inv.isFolder)
        assertEquals(5, inv.children.first().unread)
    }

    @Test
    fun prefixesReOnce() {
        listOf("hello", "Re: hello", "re: hello", "  hello  ").forEach { assertEquals("Re: hello", replySubject(it)) }
    }

    @Test
    fun aQuoteLeavesRoomForTheAnswerAndSaysWhoAndWhen() {
        val message = MailMessageDetail(from = "Ana <ana@example.org>", date = 1_797_800_000.0, text = "one\ntwo\n")
        val at = "${today.dayOfMonth} Dec 2026"
        assertEquals("\n\nOn $at, ${mailWhen(base, today, utc)}, Ana wrote:\n> one\n> two", quoteText(message, utc))
    }

    @Test
    fun putsUnreadFirstThenTheRestByNewestDay() {
        val rows = mailRows(listOf(mail("old", 3.0), mail("unread", 5.0, unread = true), mail("new", 1.0)), utc)
        assertEquals(listOf("unread"), ids(rows.unread))
        assertEquals(listOf("new", "old"), ids(rows.days.flatMap { it.second }))
        assertEquals(2, rows.days.size)
    }

    @Test
    fun timesShortenWithAge() {
        assertEquals(5, mailWhen(base, today, utc).length)
        assertEquals(3, mailWhen(base - 2 * day, today, utc).length)
        assertEquals("${today.minusDays(9).dayOfMonth} Dec", mailWhen(base - 9 * day, today, utc))
    }

    @Test
    fun theLastSyncIsAClockTimeSoItStaysTrueOnAWidget() {
        assertEquals("synced ${mailWhen(base, today, utc)}", mailSynced(base, today, utc))
        assertEquals("synced ${today.minusDays(1).dayOfMonth} Dec ${mailWhen(base, today, utc)}", mailSynced(base - day, today, utc))
        assertEquals("not synced since the desktop started", mailSynced(null, today, utc))
    }

    @Test
    fun aWidgetShowsAsManyRowsAsFitAndALowOneGivesUpItsFooter() {
        val fits = listOf(0, 60, 110, 160, 200, 230, 320, 900).map(::mailWidgetFit)
        assertEquals(listOf(3, 1, 1, 2, 3, 3, 5, 8), fits.map { it.rows })
        assertEquals(listOf(true, false, false, false, false, true, true, true), fits.map { it.footer })
    }
}
