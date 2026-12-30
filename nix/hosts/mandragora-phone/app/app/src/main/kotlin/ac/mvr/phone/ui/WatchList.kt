package ac.mvr.phone.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.lazy.LazyListState
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ChevronRight
import androidx.compose.material.icons.filled.ExpandMore
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.rotate
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import ac.mvr.phone.logic.Watch
import ac.mvr.phone.logic.WatchState
import ac.mvr.phone.logic.watchList
import ac.mvr.phone.net.WatchTrigger
import ac.mvr.phone.state.Store
import androidx.lifecycle.compose.collectAsStateWithLifecycle

@Composable
private fun OpenItem(trigger: WatchTrigger, live: Boolean, onAccept: () -> Unit) {
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.spacedBy(10.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        TriggerText(trigger, Modifier.weight(1f)) {
            val meta = trigger.meta()
            if (meta.isNotEmpty()) Label(meta)
        }
        CheckButton(live, onAccept)
    }
}

@Composable
private fun FiredGroup(store: Store, watch: Watch, items: List<WatchTrigger>, expanded: Boolean, busy: Boolean, live: Boolean) {
    val scheme = MaterialTheme.colorScheme
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .padding(top = 2.dp, bottom = 6.dp)
            .clip(RoundedCornerShape(16.dp))
            .background(scheme.surfaceContainerLow)
            .padding(start = 8.dp, end = 8.dp, top = 6.dp, bottom = 8.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        Row(modifier = Modifier.fillMaxWidth().heightIn(min = 44.dp), horizontalArrangement = Arrangement.spacedBy(6.dp), verticalAlignment = Alignment.CenterVertically) {
            Row(
                modifier = Modifier.weight(1f).heightIn(min = 44.dp).clip(RoundedCornerShape(12.dp)).clickable { store.watch.show(watch) },
                horizontalArrangement = Arrangement.spacedBy(2.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Text(watch.title, style = MaterialTheme.typography.titleMedium, maxLines = 2, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
                Icon(Icons.Filled.ChevronRight, "open the watch", tint = scheme.outline, modifier = Modifier.size(20.dp))
            }
            if (busy) Spinner() else TonalButton("accept all ${watch.needs}", live) { store.watch.ackWatch(watch) }
        }
        val shown = if (expanded) items else items.take(2)
        shown.forEach { trigger -> OpenItem(trigger, live) { store.watch.ack(trigger.id) } }
        val rest = watch.needs - 2
        if (rest > 0) {
            Text(
                if (expanded) "show fewer" else "$rest more",
                style = MaterialTheme.typography.bodyMedium,
                color = scheme.primary,
                modifier = Modifier
                    .heightIn(min = 40.dp)
                    .clip(RoundedCornerShape(10.dp))
                    .clickable { store.watch.more(watch, items.size) }
                    .padding(horizontal = 4.dp, vertical = 10.dp),
            )
        }
    }
}

@Composable
private fun StateWord(watch: Watch, busy: Boolean) {
    val scheme = MaterialTheme.colorScheme
    val style = MaterialTheme.typography.labelMedium
    when {
        busy -> Spinner()
        watch.failing -> Text("failing", style = style, color = scheme.error)
        watch.state == WatchState.FIRED -> Text("${watch.needs} open", style = style, color = scheme.primary)
        watch.state == WatchState.FEED -> Text(if (watch.open > 0) "${watch.open} open" else "quiet", style = style, color = scheme.outline)
        watch.state == WatchState.WAITING && watch.once -> Text("waiting · once", style = style, color = scheme.outline)
        else -> Text(watch.state.word, style = style, color = scheme.outline)
    }
}

@Composable
private fun WatchLine(store: Store, watch: Watch, busy: Boolean) {
    Row(
        modifier = Modifier.fillMaxWidth().heightIn(min = 48.dp).clip(RoundedCornerShape(12.dp)).clickable { store.watch.show(watch) }.padding(horizontal = 8.dp, vertical = 6.dp),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(
            watch.title,
            style = MaterialTheme.typography.bodyLarge.copy(fontSize = 15.sp, lineHeight = 21.sp, fontWeight = FontWeight.Medium),
            maxLines = 2,
            overflow = TextOverflow.Ellipsis,
            modifier = Modifier.weight(1f),
        )
        StateWord(watch, busy)
        Icon(Icons.Filled.ChevronRight, null, tint = MaterialTheme.colorScheme.outline, modifier = Modifier.size(20.dp))
    }
}

@Composable
private fun Fold(label: String, open: Boolean, onToggle: () -> Unit) {
    Row(
        modifier = Modifier.fillMaxWidth().heightIn(min = 44.dp).clip(RoundedCornerShape(12.dp)).clickable(onClick = onToggle).padding(horizontal = 6.dp, vertical = 4.dp),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Label(label)
        Icon(Icons.Filled.ExpandMore, if (open) "fold" else "unfold", tint = MaterialTheme.colorScheme.outline, modifier = Modifier.size(20.dp).rotate(if (open) 180f else 0f))
    }
}

// What every watch line needs besides the watch: the store, the running countdowns, and which watches are busy.
private class Rows(val store: Store, val deleting: Map<String, Long>, val busy: (Watch) -> Boolean)

private fun LazyListScope.lines(rows: Rows, list: List<Watch>, prefix: String) {
    items(list, key = { "$prefix-${it.key}" }) { watch ->
        val until = rows.deleting[watch.key]
        if (until != null) WatchGrace(rows.store, watch, until) else WatchLine(rows.store, watch, rows.busy(watch))
    }
}

private fun LazyListScope.folded(rows: Rows, name: String, label: String, list: List<Watch>, folds: Set<String>) {
    if (list.isEmpty()) return
    item(key = "f-$name") { Fold(label, name in folds) { rows.store.watch.fold(name) } }
    if (name in folds) lines(rows, list, name)
}

// What needs you, grouped by watch, then every watch on one line; feeds and paused fold away.
@Composable
internal fun WatchListBody(store: Store, all: List<Watch>, live: Boolean, fresh: Boolean, state: LazyListState, modifier: Modifier) {
    val open by store.watch.open.collectAsStateWithLifecycle()
    val health by store.watch.health.collectAsStateWithLifecycle()
    val history by store.watch.history.collectAsStateWithLifecycle()
    val more by store.watch.more.collectAsStateWithLifecycle()
    val folds by store.watch.folds.collectAsStateWithLifecycle()
    val working by store.watch.working.collectAsStateWithLifecycle()
    val deleting by store.watch.deleting.collectAsStateWithLifecycle()
    val said by store.watch.said.collectAsStateWithLifecycle()
    val view = watchList(all, open)
    val busy = { watch: Watch -> watch.ids.any { it in working } }
    LazyColumn(state = state, modifier = modifier, contentPadding = PaddingValues(start = 10.dp, end = 10.dp, top = 2.dp, bottom = 12.dp)) {
        watchPreamble(store, health, said, fresh)
        item(key = "h-needs") { Section("needs you · ${view.needsTotal}") }
        if (view.needs.isEmpty()) item(key = "quiet") { Text("nothing needs you", style = MaterialTheme.typography.bodyMedium, modifier = Modifier.padding(6.dp)) }
        items(view.needs, key = { "n-${it.key}" }) { watch ->
            val until = deleting[watch.key]
            val expanded = watch.key in more
            val loaded = history[watch.key]
            when {
                until != null -> WatchGrace(store, watch, until)
                expanded && loaded != null -> FiredGroup(store, watch, watch.openItems(loaded), true, busy(watch), live)
                else -> FiredGroup(store, watch, watch.openItems(open), expanded, busy(watch), live)
            }
        }
        val rows = Rows(store, deleting, busy)
        item(key = "h-watching") { Section("watching · ${view.watching.size}") }
        lines(rows, view.watching, "w")
        folded(rows, "done", "done · ${view.done.size} · fired once and stopped", view.done, folds)
        folded(rows, "feeds", "feeds · ${view.feeds.size} · never notify", view.feeds, folds)
        folded(rows, "paused", "paused · ${view.paused.size}", view.paused, folds)
    }
}
