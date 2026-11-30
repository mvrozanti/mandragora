package ac.mvr.phone.logic

import org.junit.Assert.assertEquals
import org.junit.Test
import java.time.Instant

class SharedTest {
    private val now = Instant.parse("2026-11-30T12:00:00Z").toEpochMilli()

    @Test
    fun linksPointAtThePublicPathOfTheirKind() {
        val file = SharedLink(LinkKind.FILE, "a".repeat(32), "photo.jpg", 10, null)
        val text = SharedLink(LinkKind.TEXT, "Ab_-9xyz", "a note", 10, null)
        assertEquals("https://share.mvr.ac/d/${"a".repeat(32)}", file.url)
        assertEquals("https://share.mvr.ac/p/Ab_-9xyz", text.url)
        assertEquals("p:Ab_-9xyz", text.key)
    }

    @Test
    fun newestLinkComesFirstWhicheverKind() {
        val old = SharedLink(LinkKind.FILE, "1", "old", 1, "2026-11-01T00:00:00Z")
        val mid = SharedLink(LinkKind.TEXT, "2", "mid", 1, "2026-11-15T00:00:00Z")
        val new = SharedLink(LinkKind.FILE, "3", "new", 1, "2026-11-29T00:00:00Z")
        val unknown = SharedLink(LinkKind.TEXT, "4", "unknown", 1, null)
        assertEquals(listOf("new", "mid", "old", "unknown"), newestFirst(listOf(old, unknown, new, mid)).map { it.name })
    }

    @Test
    fun sizesReadInTheLargestWholeUnit() {
        assertEquals("0 B", sizeLabel(0))
        assertEquals("1023 B", sizeLabel(1023))
        assertEquals("1.0 KB", sizeLabel(1024))
        assertEquals("2.5 MB", sizeLabel(2_621_440))
        assertEquals("1.5 GB", sizeLabel(1_610_612_736))
        assertEquals("2048.0 GB", sizeLabel(2_199_023_255_552))
    }

    @Test
    fun ageIsCoarse() {
        assertEquals("now", agoLabel("2026-11-30T11:59:30Z", now))
        assertEquals("5 m ago", agoLabel("2026-11-30T11:55:00Z", now))
        assertEquals("3 h ago", agoLabel("2026-11-30T09:00:00Z", now))
        assertEquals("2 d ago", agoLabel("2026-11-28T12:00:00Z", now))
        assertEquals("", agoLabel(null, now))
        assertEquals("", agoLabel("yesterday", now))
    }

    @Test
    fun captionsSkipWhatIsUnknown() {
        assertEquals("ana · 2.5 MB · 3 h ago", receivedCaption(" ana ", 2_621_440, "2026-11-30T09:00:00Z", now))
        assertEquals("12 B", receivedCaption("", 12, null, now))
        val link = SharedLink(LinkKind.TEXT, "x", "note", 40, "2026-11-30T11:55:00Z")
        assertEquals("text · 40 B · 5 m ago", linkCaption(link, now))
    }

    @Test
    fun saidLineCountsWhatWasSentAndWhatWasNot() {
        assertEquals("link copied · a.png", sentSaid(listOf("a.png"), 0))
        assertEquals("3 links copied", sentSaid(listOf("a", "b", "c"), 0))
        assertEquals("2 links copied · 1 not sent", sentSaid(listOf("a", "b"), 1))
        assertEquals("2 not sent", sentSaid(emptyList(), 2))
        assertEquals("nothing sent", sentSaid(emptyList(), 0))
    }

    @Test
    fun percentStaysInRange() {
        assertEquals(0, percent(10, 0))
        assertEquals(50, percent(5, 10))
        assertEquals(100, percent(12, 10))
    }

    @Test
    fun theLinkEntryTakesEverythingSharedToIt() {
        assertEquals(ShareRoute.LINK, shareRoute("audio/ogg", 1, null, toLink = true))
        assertEquals(ShareRoute.LINK, shareRoute("text/plain", 0, "a note", toLink = true))
        assertEquals(ShareRoute.LINK, shareRoute("*/*", 3, null, toLink = true))
        assertEquals(ShareRoute.NONE, shareRoute("text/plain", 0, "  ", toLink = true))
    }
}
