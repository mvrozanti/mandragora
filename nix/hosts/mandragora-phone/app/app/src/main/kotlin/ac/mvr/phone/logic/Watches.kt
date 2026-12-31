package ac.mvr.phone.logic

import ac.mvr.phone.net.WatchTrigger
import ac.mvr.phone.net.Watcher
import java.net.URI

enum class WatchState(val word: String) { FIRED("fired"), WAITING("waiting"), DONE("done"), FEED("feed"), PAUSED("paused") }

// What the screen calls a watch: one condition and every place it is watched. The server
// keeps one row per place; a watch registered from a sentence is several rows sharing a watch_id.
data class Watch(val key: String, val places: List<Watcher>) {
    private val first: Watcher get() = places.first()
    val single: Boolean get() = places.size == 1
    val title: String get() = if (single) first.title else first.condition?.takeIf { it.isNotBlank() } ?: first.title
    val condition: String? get() = first.condition
    val enabled: Boolean get() = places.any { it.enabled }
    val push: Boolean get() = places.any { it.push }
    val failing: Boolean get() = places.any { it.lastError != null }
    val nags: Boolean get() = places.any { it.requiresAck }
    val once: Boolean get() = places.any { it.stopAfter > 0 }
    val siren: Boolean get() = places.any { it.kind == ALARM_KIND }

    // A once watch that has fired: stopped by itself, not paused by you.
    val finished: Boolean get() = !enabled && places.any { it.finished }
    val ids: Set<Long> get() = places.mapTo(LinkedHashSet()) { it.id }

    // Only places that page you can need you; a feed's or a paused place's open items wait silently.
    val pushingIds: Set<Long> get() = places.filter { it.live }.mapTo(HashSet()) { it.id }
    val needs: Int get() = places.filter { it.live }.sumOf { it.openTriggerCount }
    val open: Int get() = places.sumOf { it.openTriggerCount }
    val fired: Int get() = places.sumOf { it.triggerCount }

    val state: WatchState
        get() = when {
            !enabled && !finished -> WatchState.PAUSED
            !push -> WatchState.FEED
            needs > 0 -> WatchState.FIRED
            finished -> WatchState.DONE
            else -> WatchState.WAITING
        }

    fun openItems(triggers: List<WatchTrigger>): List<WatchTrigger> {
        val pushing = pushingIds
        return triggers.filter { it.ackedAt == null && it.watcherId in pushing }.sortedByDescending { it.id }
    }
}

fun onceHint(once: Boolean): String = if (once) "one message, then it stops" else "a message every time"

fun watches(list: List<Watcher>): List<Watch> = list.groupBy { it.dropKey }.map { (key, places) -> Watch(key, places) }

data class WatchList(val needs: List<Watch>, val needsTotal: Int, val watching: List<Watch>, val done: List<Watch>, val feeds: List<Watch>, val paused: List<Watch>)

// The list screen: what needs you first, newest group on top; then every other watch in the server's order.
fun watchList(all: List<Watch>, open: List<WatchTrigger>): WatchList {
    val newest = HashMap<String, Long>()
    all.forEach { watch -> watch.openItems(open).firstOrNull()?.let { newest[watch.key] = it.id } }
    val needs = all.filter { it.state == WatchState.FIRED }.sortedByDescending { newest[it.key] ?: Long.MIN_VALUE }
    return WatchList(
        needs = needs,
        needsTotal = needs.sumOf { it.needs },
        watching = all.filter { it.state == WatchState.FIRED || it.state == WatchState.WAITING },
        done = all.filter { it.state == WatchState.DONE },
        feeds = all.filter { it.state == WatchState.FEED },
        paused = all.filter { it.state == WatchState.PAUSED },
    )
}

fun shortTarget(target: String): String {
    val web = target.startsWith("http://") || target.startsWith("https://")
    val uri = if (web) runCatching { URI(target) }.getOrNull() else null
    val host = uri?.host?.removePrefix("www.")
    return if (uri == null || host == null) target else (host + (uri.rawPath ?: "")).trimEnd('/')
}

fun plural(n: Int, word: String): String = "$n $word${if (n == 1) "" else "s"}"
