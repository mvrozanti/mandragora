package ac.mvr.phone.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.unit.dp
import ac.mvr.phone.logic.Watch
import ac.mvr.phone.logic.watches
import ac.mvr.phone.net.WatchHealth
import ac.mvr.phone.state.Store
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.first

@Composable
fun WatchCard(store: Store, onOpen: (String) -> Unit) {
    val watchers by store.watch.watchers.collectAsStateWithLifecycle()
    val open by store.watch.open.collectAsStateWithLifecycle()
    val fresh by store.watch.fresh.collectAsStateWithLifecycle()
    val list = watchers
    val count = list?.let { store.watch.openTriggerCount(it) } ?: 0
    val subtitle = when {
        list == null -> null
        count > 0 -> "$count not accepted"
        else -> "all quiet"
    }?.let { if (fresh) it else "$it · last known" }
    HomeCard(
        key = "watch", store = store,
        header = { expanded, onToggle -> CardHeader("watch", subtitle, expanded, onToggle) { onOpen("watch") } },
    ) {
        when {
            list == null -> Label("waiting for the desktop")
            open.isEmpty() -> Label("nothing fired")
            else -> open.take(2).forEach { trigger -> TriggerLine(trigger, showWatcher = true, onAccept = null) }
        }
    }
}

@Composable
internal fun HealthLines(health: WatchHealth?) {
    val current = health ?: return
    val scheme = MaterialTheme.colorScheme
    if (current.degraded.isEmpty() && current.undecidable.isEmpty()) return
    Column(
        modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(14.dp)).background(scheme.error.copy(alpha = 0.12f)).padding(horizontal = 14.dp, vertical = 10.dp),
        verticalArrangement = Arrangement.spacedBy(4.dp),
    ) {
        if (current.degraded.isNotEmpty()) {
            val reasons = current.degraded.joinToString(", ") { it.replace('_', ' ') }
            Text("watch is degraded · $reasons", style = MaterialTheme.typography.bodyMedium, color = scheme.onSurface)
        }
        current.undecidable.forEach { spec -> Label("undecidable spec · ${spec.name ?: spec.kind ?: spec.id.toString()}", color = scheme.error) }
    }
}

// Health, the result of the last action, and "last known": the top of the list and of a watch's page.
internal fun LazyListScope.watchPreamble(store: Store, health: WatchHealth?, said: String?, fresh: Boolean) {
    item(key = "health") { HealthLines(health) }
    if (said != null) item(key = "said") {
        Row(modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).clickable { store.watch.dismissSaid() }.padding(horizontal = 6.dp, vertical = 6.dp)) {
            Text(said, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.tertiary)
        }
    }
    if (!fresh) item(key = "stale") { Label("last known", modifier = Modifier.padding(start = 6.dp)) }
}

@Composable
internal fun Section(text: String) {
    Label(text, modifier = Modifier.padding(start = 6.dp, top = 14.dp, bottom = 4.dp))
}

@Composable
internal fun WatchGrace(store: Store, watch: Watch, until: Long) {
    GraceRow(watch.title, "deleting", if (watch.single) null else "all ${watch.places.size} places", until) { store.watch.undoDelete(watch) }
}

@Composable
fun WatchScreen(store: Store, onCollapse: () -> Unit) {
    val reachable by store.reachable.collectAsStateWithLifecycle()
    val watchers by store.watch.watchers.collectAsStateWithLifecycle()
    val fresh by store.watch.fresh.collectAsStateWithLifecycle()
    val page by store.watch.page.collectAsStateWithLifecycle()
    val composing by store.watch.composing.collectAsStateWithLifecycle()
    var draft by rememberSaveable { mutableStateOf("") }
    var once by rememberSaveable { mutableStateOf(false) }
    val listState = rememberLazyListState()
    DisposableEffect(Unit) {
        store.watch.viewing.value = true
        onDispose { store.watch.viewing.value = false }
    }
    LaunchedEffect(Unit) {
        while (true) {
            store.foreground.first { it }
            runCatching { store.watch.refresh() }
            delay(15_000)
        }
    }
    val live = reachable && fresh
    val all = watchers?.let { watches(it) }
    val shown = page?.let { key -> all?.firstOrNull { it.key == key } }
    BackHandler(enabled = page != null) { store.watch.back() }
    if (shown != null) {
        WatchPage(store, shown, reachable, live, fresh)
        return
    }
    Column(modifier = Modifier.fillMaxSize()) {
        ScreenHeader("watch", reachable, onCollapse)
        Banner(reachable)
        if (all == null) {
            Box(modifier = Modifier.weight(1f).fillMaxWidth().padding(18.dp), contentAlignment = Alignment.TopStart) {
                Label("waiting for the desktop")
            }
        } else {
            WatchListBody(store, all, live, fresh, listState, Modifier.weight(1f).fillMaxWidth())
        }
        if (composing) Label("building the watch, up to a minute", modifier = Modifier.padding(horizontal = 18.dp))
        OnceOrRepeat(once, reachable && !composing, Modifier.padding(start = 14.dp, end = 14.dp, top = 6.dp)) { once = it }
        PromptBar(
            value = draft,
            onChange = { draft = it },
            onSend = {
                store.watch.compose(draft, once) {
                    draft = ""
                    once = false
                }
            },
            placeholder = "what are you waiting for",
            enabled = reachable && !composing,
        )
        Notice(store, Modifier.padding(horizontal = 14.dp, vertical = 10.dp))
    }
}
