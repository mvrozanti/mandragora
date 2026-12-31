package ac.mvr.phone.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import ac.mvr.phone.logic.Watch
import ac.mvr.phone.logic.plural
import ac.mvr.phone.logic.shortTarget
import ac.mvr.phone.net.WatchTrigger
import ac.mvr.phone.net.Watcher
import ac.mvr.phone.state.Store
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import kotlinx.coroutines.delay

private const val SHOWN = 30
private const val ARMED_MS = 4_000L

@Composable
private fun PageHeader(reachable: Boolean, onBack: () -> Unit) {
    Row(
        modifier = Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 6.dp),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Row(
            modifier = Modifier.clip(RoundedCornerShape(12.dp)).clickable(onClick = onBack).padding(horizontal = 6.dp, vertical = 6.dp),
            horizontalArrangement = Arrangement.spacedBy(4.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Icon(Icons.AutoMirrored.Filled.ArrowBack, "back to the list", modifier = Modifier.size(24.dp))
            Text("watch", style = MaterialTheme.typography.titleLarge)
        }
        Reachability(reachable)
    }
}

@Composable
private fun Place(store: Store, place: Watcher, single: Boolean, busy: Boolean, live: Boolean) {
    val scheme = MaterialTheme.colorScheme
    Row(
        modifier = Modifier.fillMaxWidth().alpha(if (place.enabled) 1f else 0.55f).padding(6.dp),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Column(modifier = Modifier.weight(1f)) {
            Text("${place.kind} · ${shortTarget(place.target)}", style = MaterialTheme.typography.bodyMedium, maxLines = 2, overflow = TextOverflow.Ellipsis)
            val error = place.lastError
            when {
                error != null -> Text(error, style = MaterialTheme.typography.bodySmall, color = scheme.error, maxLines = 3, overflow = TextOverflow.Ellipsis)
                place.finished -> Label("stopped after firing")
                !place.enabled -> Label("paused")
                place.lastPolledAt != null -> Label("polled ${agoIso(place.lastPolledAt)}")
                else -> Label("not polled yet")
            }
        }
        if (!single) {
            if (busy) {
                Spinner()
            } else {
                TonalButton(if (place.enabled) "pause" else "resume", live) { store.watch.toggle(place.id) }
                TonalButton("poll", live) { store.watch.poll(place.id) }
            }
        }
    }
}

@Composable
private fun RowScope.Action(text: String, weight: Float, tone: Color, onTone: Color, enabled: Boolean, busy: Boolean = false, onTap: () -> Unit) {
    Box(
        modifier = Modifier
            .weight(weight)
            .height(48.dp)
            .alpha(if (enabled || busy) 1f else 0.4f)
            .clip(RoundedCornerShape(14.dp))
            .background(tone)
            .clickable(enabled = enabled, onClick = onTap),
        contentAlignment = Alignment.Center,
    ) {
        if (busy) Spinner() else Text(text, style = ButtonText.copy(fontSize = 14.sp, fontWeight = FontWeight.Medium), color = onTone, maxLines = 1)
    }
}

private fun LazyListScope.fired(store: Store, watch: Watch, history: List<WatchTrigger>?, live: Boolean) {
    item(key = "h-fired") {
        val label = if (watch.push) "fired · ${watch.fired} · ${watch.open} not accepted" else "feed · ${plural(watch.fired, "item")} · newest ${minOf(SHOWN, history?.size ?: 0)}"
        Section(label)
    }
    when {
        history == null -> item(key = "loading") { Label("loading what fired", modifier = Modifier.padding(6.dp)) }
        history.isEmpty() -> item(key = "nothing") { Label("nothing has fired yet", modifier = Modifier.padding(6.dp)) }
        else -> {
            val open = history.count { it.ackedAt == null }
            items(history.take(maxOf(SHOWN, open)), key = { "t-${it.id}" }) { trigger ->
                Box(modifier = Modifier.padding(horizontal = 6.dp, vertical = 7.dp)) {
                    TriggerLine(trigger, showWatcher = false, onAccept = { store.watch.ack(trigger.id) }, acceptEnabled = live)
                }
            }
        }
    }
}

// Two taps, because it is as loud as the real thing on the phone and the desktop.
@Composable
private fun SirenTest(enabled: Boolean, onTest: () -> Unit) {
    var armed by remember { mutableStateOf(false) }
    LaunchedEffect(armed) {
        if (armed) {
            delay(ARMED_MS)
            armed = false
        }
    }
    Row(
        modifier = Modifier.fillMaxWidth().padding(horizontal = 6.dp, vertical = 8.dp),
        horizontalArrangement = Arrangement.spacedBy(10.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        TonalButton(if (armed) "tap again" else "test the siren", enabled) {
            if (armed) onTest()
            armed = !armed
        }
        Label("loud · here and on the desktop", modifier = Modifier.weight(1f))
    }
}

// The watch's four actions in one row at the bottom, or its countdown while a delete waits.
@Composable
private fun WatchActions(store: Store, watch: Watch, live: Boolean, busy: Boolean, deletingUntil: Long?) {
    val scheme = MaterialTheme.colorScheme
    if (deletingUntil != null) {
        Box(modifier = Modifier.padding(start = 10.dp, end = 10.dp, top = 8.dp, bottom = 10.dp)) { WatchGrace(store, watch, deletingUntil) }
        return
    }
    HorizontalDivider(color = scheme.outlineVariant)
    Row(
        modifier = Modifier.fillMaxWidth().padding(start = 10.dp, end = 10.dp, top = 8.dp, bottom = 10.dp),
        horizontalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        val usable = live && !busy
        Action("accept all", 1.25f, scheme.primary, scheme.onPrimary, usable && watch.open > 0, busy) { store.watch.ackWatch(watch) }
        val switch = if (watch.enabled) "pause" else if (watch.finished) "watch again" else "resume"
        Action(switch, 1.1f, scheme.surfaceContainerHigh, scheme.onSurface, usable) { store.watch.toggleWatch(watch) }
        Action("poll now", 1f, scheme.surfaceContainerHigh, scheme.onSurface, usable) { store.watch.pollWatch(watch) }
        Action(if (watch.single) "delete" else "delete all", 1f, scheme.errorContainer, scheme.onErrorContainer, usable) { store.watch.delete(watch) }
    }
}

@Composable
internal fun WatchPage(store: Store, watch: Watch, reachable: Boolean, live: Boolean, fresh: Boolean) {
    val history by store.watch.history.collectAsStateWithLifecycle()
    val health by store.watch.health.collectAsStateWithLifecycle()
    val said by store.watch.said.collectAsStateWithLifecycle()
    val working by store.watch.working.collectAsStateWithLifecycle()
    val deleting by store.watch.deleting.collectAsStateWithLifecycle()
    val scheme = MaterialTheme.colorScheme
    Column(modifier = Modifier.fillMaxSize()) {
        PageHeader(reachable) { store.watch.back() }
        Banner(reachable)
        LazyColumn(
            modifier = Modifier.weight(1f).fillMaxWidth(),
            contentPadding = PaddingValues(start = 10.dp, end = 10.dp, top = 2.dp, bottom = 12.dp),
        ) {
            watchPreamble(store, health, said, fresh)
            item(key = "title") {
                Text(
                    watch.title,
                    style = MaterialTheme.typography.titleLarge.copy(lineHeight = 26.sp),
                    modifier = Modifier.padding(start = 6.dp, end = 6.dp, top = 6.dp, bottom = 4.dp),
                )
            }
            val condition = watch.condition
            if (watch.single && !condition.isNullOrBlank() && condition != watch.title) item(key = "condition") {
                Text(condition, style = MaterialTheme.typography.bodyMedium, color = scheme.onSurfaceVariant, modifier = Modifier.padding(start = 6.dp, end = 6.dp, bottom = 4.dp))
            }
            val notes = listOfNotNull("a feed · never notifies".takeIf { !watch.push }, "nags until accepted".takeIf { watch.nags })
            if (notes.isNotEmpty()) item(key = "notes") { Label(notes.joinToString(" · "), modifier = Modifier.padding(horizontal = 6.dp)) }
            if (watch.siren) item(key = "siren") { SirenTest(watch.enabled && live && watch.ids.none { it in working }) { store.watch.testAlarm(watch) } }
            if (watch.push && !watch.siren) item(key = "once") {
                val busy = watch.ids.any { it in working }
                OnceOrRepeat(watch.once, live && !busy, Modifier.padding(horizontal = 6.dp, vertical = 6.dp)) { store.watch.setOnce(watch, it) }
            }
            item(key = "h-places") { Section(if (watch.single) "watches one place" else "watches ${watch.places.size} places") }
            items(watch.places, key = { "p-${it.id}" }) { place -> Place(store, place, watch.single, place.id in working, live) }
            fired(store, watch, history[watch.key], live)
        }
        WatchActions(store, watch, live, watch.ids.any { it in working }, deleting[watch.key])
        Notice(store, Modifier.padding(horizontal = 14.dp, vertical = 10.dp))
    }
}
