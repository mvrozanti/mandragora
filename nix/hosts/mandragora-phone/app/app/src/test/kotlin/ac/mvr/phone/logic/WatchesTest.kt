package ac.mvr.phone.logic

import ac.mvr.phone.net.WatchTrigger
import ac.mvr.phone.net.Watcher
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class WatchesTest {
    private fun place(id: Long, watch: Long? = null, condition: String? = null) =
        Watcher(id = id, kind = "rss", target = "https://example.invalid/$id", name = "place $id", condition = condition, watchId = watch)

    private fun trigger(id: Long, watcher: Long, acked: Boolean = false) =
        WatchTrigger(id = id, watcherId = watcher, title = "t$id", ackedAt = if (acked) "2026-12-20T00:00:00Z" else null)

    @Test
    fun placesOfOneWatchFoldIntoOneTitledByItsCondition() {
        val all = watches(listOf(place(1, watch = 4, condition = "electrum news"), place(2, watch = 4, condition = "electrum news"), place(3)))
        assertEquals(listOf("watch-4", "watcher-3"), all.map { it.key })
        assertEquals("electrum news", all[0].title)
        assertEquals("place 3", all[1].title)
        assertEquals(2, all[0].places.size)
    }

    @Test
    fun aFeedOrAPausedPlaceNeverNeedsYou() {
        val places = listOf(
            place(1, watch = 9).copy(openTriggerCount = 3),
            place(2, watch = 9).copy(push = false, openTriggerCount = 5),
            place(3, watch = 9).copy(enabled = false, openTriggerCount = 7),
        )
        val watch = watches(places).single()
        assertEquals(3, watch.needs)
        assertEquals(15, watch.open)
        assertEquals(WatchState.FIRED, watch.state)
        val open = listOf(trigger(10, 1), trigger(11, 2), trigger(12, 3), trigger(13, 1, acked = true))
        assertEquals(listOf(10L), watch.openItems(open).map { it.id })
    }

    @Test
    fun stateFollowsTheWatchAsAWhole() {
        assertEquals(WatchState.PAUSED, watches(listOf(place(1).copy(enabled = false, openTriggerCount = 2))).single().state)
        assertEquals(WatchState.FEED, watches(listOf(place(1).copy(push = false, openTriggerCount = 2))).single().state)
        assertEquals(WatchState.WAITING, watches(listOf(place(1).copy(triggerCount = 4))).single().state)
        assertEquals(WatchState.WAITING, watches(listOf(place(1))).single().state)
        assertEquals(WatchState.FIRED, watches(listOf(place(1, watch = 2).copy(enabled = false), place(3, watch = 2).copy(openTriggerCount = 1))).single().state)
    }

    @Test
    fun aOnceWatchThatFiredNeedsYouThenIsDone() {
        val fired = place(1, watch = 2).copy(enabled = false, finished = true, stopAfter = 1, triggerCount = 1, openTriggerCount = 1)
        val other = place(3, watch = 2).copy(enabled = false, finished = true, stopAfter = 1)
        val watch = watches(listOf(fired, other)).single()
        assertEquals(WatchState.FIRED, watch.state)
        assertEquals(listOf(10L), watch.openItems(listOf(trigger(10, 1))).map { it.id })
        val accepted = watches(listOf(fired.copy(openTriggerCount = 0), other)).single()
        assertEquals(WatchState.DONE, accepted.state)
        assertTrue(accepted.once && accepted.finished)
        assertEquals(listOf("watch-2"), watchList(listOf(accepted), emptyList()).done.map { it.key })
        val running = watches(listOf(fired, other.copy(enabled = true, finished = false))).single()
        assertFalse(running.finished)
    }

    @Test
    fun theChoiceSaysWhatItMeans() {
        assertEquals("one message, then it stops", onceHint(true))
        assertEquals("a message every time", onceHint(false))
        assertFalse(watches(listOf(place(1))).single().once)
    }

    @Test
    fun theListPutsTheNewestFiredGroupFirstAndFoldsFeedsAndPaused() {
        val all = watches(
            listOf(
                place(1).copy(openTriggerCount = 1, triggerCount = 1),
                place(2).copy(openTriggerCount = 2, triggerCount = 2),
                place(3),
                place(4).copy(push = false),
                place(5).copy(enabled = false),
            ),
        )
        val view = watchList(all, listOf(trigger(20, 1), trigger(30, 2), trigger(31, 2)))
        assertEquals(listOf("watcher-2", "watcher-1"), view.needs.map { it.key })
        assertEquals(3, view.needsTotal)
        assertEquals(listOf("watcher-1", "watcher-2", "watcher-3"), view.watching.map { it.key })
        assertEquals(listOf("watcher-4"), view.feeds.map { it.key })
        assertEquals(listOf("watcher-5"), view.paused.map { it.key })
    }

    @Test
    fun targetsShortenToHostAndPath() {
        assertEquals("example.org/feed", shortTarget("https://www.example.org/feed/"))
        assertEquals("spesmilo/electrum", shortTarget("spesmilo/electrum"))
        assertEquals("1 place", plural(1, "place"))
        assertEquals("5 places", plural(5, "place"))
    }
}
