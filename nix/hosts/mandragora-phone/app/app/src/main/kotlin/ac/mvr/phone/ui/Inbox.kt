package ac.mvr.phone.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.State
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import ac.mvr.phone.logic.InboxRow
import ac.mvr.phone.logic.body
import ac.mvr.phone.logic.dayLabel
import ac.mvr.phone.logic.headline
import ac.mvr.phone.logic.inboxPage
import ac.mvr.phone.net.InboxItem
import ac.mvr.phone.state.Store
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import kotlinx.coroutines.delay
import java.time.Instant
import java.time.ZoneId

private fun since(ts: Double): String {
    val seconds = (System.currentTimeMillis() / 1000.0 - ts).toLong().coerceAtLeast(0)
    return when {
        seconds < 60 -> "now"
        seconds < 3600 -> "${seconds / 60} min"
        seconds < 86_400 -> "${seconds / 3600} h"
        else -> "${seconds / 86_400} d"
    }
}

// Whether a loop or a dead service is still open depends on how long since its last page, so the page is re-read every minute.
@Composable
private fun minuteClock(): State<Double> = produceState(System.currentTimeMillis() / 1000.0) {
    while (true) {
        delay(60_000)
        value = System.currentTimeMillis() / 1000.0
    }
}

@Composable
internal fun ActionChip(text: String, tone: Color, onTone: Color, onTap: () -> Unit) {
    Box(
        modifier = Modifier
            .clip(RoundedCornerShape(999.dp))
            .background(tone)
            .clickable(onClick = onTap)
            .padding(horizontal = 12.dp, vertical = 6.dp),
    ) {
        Text(text, style = MaterialTheme.typography.labelLarge, color = onTone)
    }
}

@Composable
private fun InboxLine(row: InboxRow, fresh: Boolean, open: Boolean) {
    val scheme = MaterialTheme.colorScheme
    val item = row.newest
    val loud = open || item.alert
    Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalAlignment = Alignment.CenterVertically) {
            if (fresh) Box(modifier = Modifier.size(6.dp).clip(CircleShape).background(if (loud) scheme.error else scheme.primary))
            Label(listOfNotNull(item.source, since(item.ts), "still open".takeIf { open }).joinToString(" · "), color = if (loud) scheme.error else scheme.outline)
        }
        Text(item.headline(), style = MaterialTheme.typography.bodyMedium, maxLines = 2, overflow = TextOverflow.Ellipsis)
    }
}

@Composable
fun InboxCard(store: Store, onOpen: (String) -> Unit) {
    val items by store.inbox.items.collectAsStateWithLifecycle()
    val unread by store.inbox.unread.collectAsStateWithLifecycle()
    val read by store.inbox.read.collectAsStateWithLifecycle()
    val live by store.inbox.live.collectAsStateWithLifecycle()
    val now by minuteClock()
    val page = remember(items, now) { inboxPage(items, now, ZoneId.systemDefault()) }
    val subtitle = when {
        page.open.isNotEmpty() -> "${page.open.size} still open"
        unread > 0 -> "$unread new"
        live -> "listening"
        else -> "not listening"
    }
    HomeCard(
        key = "inbox", store = store,
        header = { expanded, onToggle -> CardHeader("inbox", subtitle, expanded, onToggle) { onOpen("inbox") } },
    ) {
        val top = page.rows.take(2)
        if (top.isEmpty()) Label("nothing from the desktop yet")
        top.forEach { row ->
            Box(modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(10.dp)).clickable { onOpen("inbox") }) {
                InboxLine(row, row.ids.any { it > read }, row in page.open)
            }
        }
    }
}

// The messages before the newest one in a folded line, newest first.
@Composable
private fun Earlier(items: List<InboxItem>) {
    Column(verticalArrangement = Arrangement.spacedBy(6.dp), modifier = Modifier.padding(top = 4.dp)) {
        items.asReversed().forEach { item ->
            Label("before · ${since(item.ts)} ago")
            Text(item.text, style = MaterialTheme.typography.bodySmall, maxLines = 6, overflow = TextOverflow.Ellipsis)
        }
    }
}

@Composable
private fun InboxRowCard(row: InboxRow, open: Boolean, fresh: Boolean, onOpen: (String) -> Unit, onDismiss: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val item = row.newest
    var expanded by rememberSaveable(item.id) { mutableStateOf(false) }
    val loud = open || (fresh && item.alert)
    val body = item.body()
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(16.dp))
            .background(if (open) scheme.error.copy(alpha = 0.10f) else scheme.surfaceContainerLow)
            .clickable { expanded = !expanded }
            .padding(horizontal = 14.dp, vertical = 12.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalAlignment = Alignment.CenterVertically) {
            if (fresh) Box(modifier = Modifier.size(6.dp).clip(CircleShape).background(if (loud) scheme.error else scheme.primary))
            val count = if (row.items.size > 1) "${row.items.size} messages" else null
            Label(listOfNotNull(item.source, since(item.ts), count).joinToString(" · "), color = if (loud) scheme.error else scheme.outline)
        }
        Text(item.headline(), style = MaterialTheme.typography.titleMedium, maxLines = if (expanded) Int.MAX_VALUE else 2, overflow = TextOverflow.Ellipsis)
        if (body.isNotEmpty()) {
            Text(body, style = MaterialTheme.typography.bodyMedium, maxLines = if (expanded) Int.MAX_VALUE else 4, overflow = TextOverflow.Ellipsis)
        }
        if (expanded && row.items.size > 1) Earlier(row.items.dropLast(1))
        RowActions(item, onOpen, onDismiss)
    }
}

@Composable
private fun RowActions(item: InboxItem, onOpen: (String) -> Unit, onDismiss: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val uri = LocalUriHandler.current
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        val target = item.open
        if (target != null && target != "inbox") ActionChip("open $target", scheme.primaryContainer, scheme.onPrimaryContainer) { onOpen(target) }
        item.link?.let { link -> ActionChip("link", scheme.surfaceContainerHigh, scheme.onSurface) { runCatching { uri.openUri(link) } } }
        ActionChip("dismiss", scheme.surfaceContainerHigh, scheme.onSurfaceVariant, onDismiss)
    }
}

@Composable
private fun InboxHead(live: Boolean, armed: Boolean, onClear: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
        Label(if (live) "listening · newest first" else "not listening · last known")
        ActionChip(
            if (armed) "tap again" else "clear all",
            if (armed) scheme.error else scheme.surfaceContainerHigh,
            if (armed) scheme.onError else scheme.onSurface,
            onClear,
        )
    }
}

@Composable
fun InboxScreen(store: Store, onCollapse: () -> Unit, onOpen: (String) -> Unit) {
    val reachable by store.reachable.collectAsStateWithLifecycle()
    val items by store.inbox.items.collectAsStateWithLifecycle()
    val live by store.inbox.live.collectAsStateWithLifecycle()
    val readAtOpen = remember { store.inbox.read.value }
    var armed by remember { mutableStateOf(false) }
    val now by minuteClock()
    val zone = remember { ZoneId.systemDefault() }
    val page = remember(items, now) { inboxPage(items, now, zone) }
    val today = Instant.ofEpochMilli((now * 1000).toLong()).atZone(zone).toLocalDate()
    DisposableEffect(Unit) {
        store.inbox.viewing.value = true
        onDispose { store.inbox.viewing.value = false }
    }
    LaunchedEffect(items.lastOrNull()?.id) { store.inbox.markRead() }
    LaunchedEffect(armed) {
        if (armed) {
            delay(4_000)
            armed = false
        }
    }
    val row: @Composable (InboxRow, Boolean) -> Unit = { line, open ->
        InboxRowCard(line, open, fresh = line.ids.any { it > readAtOpen }, onOpen = onOpen, onDismiss = { store.inbox.dismiss(line.ids) })
    }
    Column(modifier = Modifier.fillMaxSize()) {
        ScreenHeader("inbox", reachable, onCollapse)
        Banner(reachable)
        if (page.rows.isEmpty()) {
            Box(modifier = Modifier.weight(1f).fillMaxWidth().padding(18.dp), contentAlignment = Alignment.TopStart) {
                Label(if (live) "nothing from the desktop yet" else "waiting for the desktop")
            }
        } else {
            LazyColumn(
                modifier = Modifier.weight(1f).fillMaxWidth(),
                contentPadding = PaddingValues(start = 14.dp, end = 14.dp, top = 2.dp, bottom = 12.dp),
                verticalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                item(key = "head") {
                    InboxHead(live, armed) {
                        if (armed) store.inbox.clear()
                        armed = !armed
                    }
                }
                if (page.open.isNotEmpty()) {
                    item(key = "open") { Section("still open") }
                    items(page.open, key = { it.newest.id }) { row(it, true) }
                }
                page.days.forEach { (day, rows) ->
                    item(key = "day-$day") { Section(dayLabel(day, today)) }
                    items(rows, key = { it.newest.id }) { row(it, false) }
                }
            }
        }
        Notice(store, Modifier.padding(horizontal = 14.dp, vertical = 10.dp))
    }
}
