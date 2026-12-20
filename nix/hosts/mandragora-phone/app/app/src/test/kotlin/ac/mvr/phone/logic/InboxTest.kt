package ac.mvr.phone.logic

import ac.mvr.phone.net.InboxItem
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.LocalDate
import java.time.ZoneOffset

class InboxTest {
    private val hour = 3600.0
    private val now = 1_797_800_000.0

    private fun health(id: Long, text: String, hoursAgo: Double, level: String = "info") =
        InboxItem(id = id, ts = now - hoursAgo * hour, title = "health", text = text, source = "health", level = level)

    private fun keyed(id: Long, hoursAgo: Double, state: String, repeats: Long? = null) =
        health(id, "page $id", hoursAgo).copy(
            ref = buildJsonObject {
                put("key", "health/mandragora/x.service")
                put("state", state)
                repeats?.let { put("repeats", it) }
            },
        )

    @Test
    fun aWatchPushStaysOnTheWatchScreenButWatchNewsStays() {
        val push = InboxItem(
            id = 1, ts = now, title = "github_release · anthropics/claude-code", text = "v2", source = "watch", open = "watch",
            ref = buildJsonObject {
                put("event", 77)
                put("watcher", 5)
            },
        )
        val done = InboxItem(id = 2, ts = now, title = "watch complete", text = "electrum\nfired 3 times and has stopped", source = "watch", open = "watch")
        assertTrue(push.isWatchCopy())
        assertEquals(77L, push.watchEvent())
        assertEquals(5L, push.watcherId())
        assertFalse(done.isWatchCopy())
        assertEquals(listOf(listOf(2L)), inboxRows(listOf(push, done)).map { it.ids })
    }

    @Test
    fun aFailureFollowedByItsRecoveryIsOneClosedLine() {
        val items = listOf(
            health(124, "FAILED on mandragora: recent-files-filter.service (start-limit-hit, exit 0)\n\nQuiet until it succeeds again.", 37.3),
            health(125, "RECOVERED on mandragora: recent-files-filter.service succeeded after 34min failing (1 failed runs)", 36.7),
            health(126, "FAILED on mandragora: chess-lens-backup.service (exit-code, exit 1)", 36.5),
        )
        val page = inboxPage(items, now, ZoneOffset.UTC)
        assertEquals(listOf(listOf(126L)), page.open.map { it.ids })
        assertEquals(listOf(124L, 125L), page.days.flatMap { it.second }.single().ids)
    }

    @Test
    fun aKeyedFailureStaysOpenUntilClosedAndTheNextFailureIsANewLine() {
        val rows = inboxRows(listOf(keyed(1, 50.0, "open"), keyed(2, 40.0, "closed"), keyed(3, 2.0, "open")))
        assertEquals(listOf(listOf(3L), listOf(1L, 2L)), rows.map { it.ids })
        assertTrue(rows[0].open(now))
        assertFalse(rows[1].open(now))
    }

    @Test
    fun aLoopIsOpenOnlyWhileItKeepsPaging() {
        val paging = inboxRows(listOf(keyed(1, 3.0, "open", 3600), keyed(2, 1.5, "open", 3600)))
        assertEquals(listOf(listOf(1L, 2L)), paging.map { it.ids })
        assertTrue(paging.single().open(now))
        val stopped = inboxRows(listOf(keyed(1, 3.0, "open", 3600)))
        assertFalse(stopped.single().open(now))
        val again = inboxRows(listOf(keyed(1, 9.0, "open", 3600), keyed(2, 1.0, "open", 3600)))
        assertEquals(listOf(listOf(2L), listOf(1L)), again.map { it.ids })
    }

    @Test
    fun crashLoopsAndDeadServicesSentBeforeKeysAreReadOffTheHeadline() {
        val loop = health(91, "CRASH LOOP on mandragora: ofin-ask.service failed 5 times in 1min (exit-code, exit 1)", 0.5, level = "alert")
        val still = health(92, "STILL LOOPING on mandragora: ofin-ask.service, 9 failures over 1h 2min", 0.1, level = "alert")
        val down = health(93, "DOWN on mandragora: a.service, b.service\n\na.service stopped 5min ago", 0.2, level = "alert")
        assertEquals(Thread("health/mandragora/ofin-ask.service", open = true, repeats = 3600), loop.thread())
        assertEquals(loop.thread(), still.thread())
        assertEquals("health/mandragora/down", down.thread()?.key)
        assertEquals(listOf(listOf(93L), listOf(91L, 92L)), inboxPage(listOf(loop, down, still), now, ZoneOffset.UTC).open.map { it.ids })
    }

    @Test
    fun aTitleThatOnlyNamesTheSourceGivesWayToTheFirstLine() {
        val disk = InboxItem(id = 1, title = "Disk", text = "Unused 90+ days, 9.9 GB in all:\nHollow Knight: Silksong 9.9 GB", source = "disk")
        val mentor = InboxItem(id = 2, title = "mentor", text = "How did the week end?", source = "plugin")
        assertEquals("Unused 90+ days, 9.9 GB in all:", disk.headline())
        assertEquals("Hollow Knight: Silksong 9.9 GB", disk.body())
        assertEquals("mentor", mentor.headline())
        assertEquals("How did the week end?", mentor.body())
    }

    @Test
    fun theRestIsGroupedByDayNewestFirst() {
        val today = LocalDate.of(2026, 12, 20)
        val items = listOf(
            InboxItem(id = 1, ts = 1_797_422_400.0, title = "a", text = "a", source = "disk"),
            InboxItem(id = 2, ts = 1_797_642_000.0, title = "b", text = "b", source = "disk"),
            InboxItem(id = 3, ts = 1_797_674_400.0, title = "c", text = "c", source = "disk"),
        )
        val days = inboxPage(items, now, ZoneOffset.UTC).days
        assertEquals(listOf(LocalDate.of(2026, 12, 19), LocalDate.of(2026, 12, 16)), days.map { it.first })
        assertEquals(listOf(listOf(3L), listOf(2L)), days[0].second.map { it.ids })
        assertEquals("yesterday", dayLabel(days[0].first, today))
        assertEquals("wed 16 dec", dayLabel(days[1].first, today))
        assertEquals("today", dayLabel(today, today))
    }
}
