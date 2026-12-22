package ac.mvr.phone.ui

import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material3.Icon
import androidx.compose.material3.LinearProgressIndicator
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
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import ac.mvr.phone.logic.SharedLink
import ac.mvr.phone.logic.linkCaption
import ac.mvr.phone.logic.percent
import ac.mvr.phone.logic.receivedCaption
import ac.mvr.phone.net.ShareItem
import ac.mvr.phone.state.Sending
import ac.mvr.phone.state.ShareStore
import ac.mvr.phone.state.Store
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.first

@Composable
private fun SendingLine(sending: Sending) {
    val scheme = MaterialTheme.colorScheme
    val more = if (sending.left > 0) " · ${sending.left} more" else ""
    Column(modifier = Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(6.dp)) {
        val what = if (sending.name.isEmpty()) "waiting for the desktop" else "sending ${sending.name} · ${percent(sending.done, sending.total)}%"
        Label("$what$more", color = scheme.primary)
        if (sending.total > 0) {
            LinearProgressIndicator(
                progress = { percent(sending.done, sending.total) / 100f },
                modifier = Modifier.fillMaxWidth(),
                color = scheme.primary,
                trackColor = scheme.surfaceContainerHigh,
            )
        } else {
            LinearProgressIndicator(modifier = Modifier.fillMaxWidth(), color = scheme.primary, trackColor = scheme.surfaceContainerHigh)
        }
    }
}

@Composable
private fun ReceivedLine(item: ShareItem, now: Long) {
    Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
        Text(item.shown, style = MaterialTheme.typography.bodyLarge, maxLines = 1, overflow = TextOverflow.Ellipsis)
        Label(receivedCaption(item.sender, item.size, item.ts, now))
    }
}

@Composable
fun ShareCard(store: Store, onOpen: (String) -> Unit) {
    val received by store.share.received.collectAsStateWithLifecycle()
    val fresh by store.share.fresh.collectAsStateWithLifecycle()
    val sending by store.share.sending.collectAsStateWithLifecycle()
    val list = received
    val subtitle = when {
        list == null -> null
        list.isEmpty() -> "nothing received"
        else -> "${list.size} received"
    }?.let { if (fresh) it else "$it · last known" }
    val now = System.currentTimeMillis()
    HomeCard(
        key = "share", store = store,
        header = { expanded, onToggle -> CardHeader("share", subtitle, expanded, onToggle) { onOpen("share") } },
    ) {
        sending?.let { SendingLine(it) }
        when {
            list == null -> Label("waiting for the desktop")
            list.isEmpty() -> Label("share.mvr.ac · send a file from any app with \"public link\"")
            else -> list.take(2).forEach { item ->
                Box(modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(10.dp)).clickable { onOpen("share") }) { ReceivedLine(item, now) }
            }
        }
    }
}

@Composable
private fun DeleteChip(armed: Boolean, working: Boolean, idle: String, enabled: Boolean, onTap: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val text = when {
        working -> "deleting"
        armed -> "tap again"
        else -> idle
    }
    ChatChip(text, if (armed) scheme.error else scheme.surfaceContainerHigh, if (armed) scheme.onError else scheme.error, enabled = enabled && !working, onTap = onTap)
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun ReceivedRow(store: Store, item: ShareItem, now: Long, enabled: Boolean) {
    val scheme = MaterialTheme.colorScheme
    val working by store.share.working.collectAsStateWithLifecycle()
    val saved by store.share.saved.collectAsStateWithLifecycle()
    val armed by store.share.armed.collectAsStateWithLifecycle()
    val opening by store.viewer.opening.collectAsStateWithLifecycle()
    val key = ShareStore.receivedKey(item.id)
    val progress = working[item.id]
    val fetched = opening[key]
    Column(
        modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(14.dp)).background(scheme.surfaceContainerLow).padding(horizontal = 14.dp, vertical = 10.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        Box(modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(10.dp)).clickable(enabled = fetched == null, onClickLabel = "open") { store.viewer.openReceived(item) }) {
            ReceivedLine(item, now)
        }
        if (item.message.isNotBlank()) {
            Text(item.message.trim(), style = MaterialTheme.typography.bodySmall, color = scheme.onSurfaceVariant, maxLines = 4, overflow = TextOverflow.Ellipsis)
        }
        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            val isSaved = item.id in saved
            val label = when {
                progress != null -> "saving $progress%"
                isSaved -> "saved"
                else -> "save"
            }
            ChatChip(if (fetched == null) "open" else "opening $fetched%", scheme.primary, scheme.onPrimary, enabled = fetched == null) { store.viewer.openReceived(item) }
            ChatChip(label, scheme.surfaceContainerHigh, scheme.onSurface, enabled = enabled && !isSaved && progress == null) { store.share.save(item) }
            DeleteChip(armed == key, key in working, "delete", enabled) { store.share.tapDelete(key) }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun LinkRow(store: Store, link: SharedLink, now: Long, enabled: Boolean) {
    val scheme = MaterialTheme.colorScheme
    val working by store.share.working.collectAsStateWithLifecycle()
    val armed by store.share.armed.collectAsStateWithLifecycle()
    Column(
        modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(14.dp)).background(scheme.surfaceContainerLow).padding(horizontal = 14.dp, vertical = 10.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        Column(modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(10.dp)).clickable { store.share.copyLink(link) }, verticalArrangement = Arrangement.spacedBy(2.dp)) {
            Text(link.name, style = MaterialTheme.typography.bodyLarge, maxLines = 2, overflow = TextOverflow.Ellipsis)
            Label(linkCaption(link, now))
        }
        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            ChatChip("copy link", scheme.surfaceContainerHigh, scheme.onSurface) { store.share.copyLink(link) }
            ChatChip("share", scheme.surfaceContainerHigh, scheme.onSurface) { store.share.files.shareText(link.url) }
            DeleteChip(armed == link.key, link.key in working, "revoke", enabled) { store.share.tapDelete(link.key) }
        }
    }
}

@Composable
private fun PickButton(enabled: Boolean, onClick: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    Box(
        modifier = Modifier
            .padding(start = 6.dp, end = 4.dp, top = 6.dp, bottom = 6.dp)
            .size(44.dp)
            .clip(CircleShape)
            .background(scheme.onSurface.copy(alpha = if (enabled) 0.09f else 0.04f))
            .clickable(enabled = enabled, onClick = onClick),
        contentAlignment = Alignment.Center,
    ) {
        Icon(Icons.Filled.Add, "send a file", tint = if (enabled) scheme.onSurface else scheme.onSurface.copy(alpha = 0.4f), modifier = Modifier.size(22.dp))
    }
}

private fun LazyListScope.status(said: String?, sending: Sending?, stale: Boolean, onDismiss: () -> Unit) {
    if (said != null) item(key = "said") {
        Row(modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).clickable(onClick = onDismiss).padding(horizontal = 6.dp, vertical = 6.dp)) {
            Text(said, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.tertiary)
        }
    }
    if (sending != null) item(key = "sending") { Box(modifier = Modifier.padding(horizontal = 6.dp)) { SendingLine(sending) } }
    if (stale) item(key = "stale") { Label("last known", modifier = Modifier.padding(start = 6.dp)) }
}

private fun <T : Any> LazyListScope.section(name: String, list: List<T>?, empty: String, key: (T) -> Any, row: @Composable (T) -> Unit) {
    item(key = "h-$name") { Label(if (list == null) name else "$name · ${list.size}", modifier = Modifier.padding(start = 6.dp, top = 8.dp)) }
    when {
        list == null -> item(key = "wait-$name") { Label("waiting for the desktop", modifier = Modifier.padding(start = 6.dp)) }
        list.isEmpty() -> item(key = "none-$name") { Label(empty, modifier = Modifier.padding(start = 6.dp)) }
        else -> items(list, key = key) { row(it) }
    }
}

@Composable
fun ShareScreen(store: Store, onCollapse: () -> Unit) {
    val reachable by store.reachable.collectAsStateWithLifecycle()
    val received by store.share.received.collectAsStateWithLifecycle()
    val links by store.share.links.collectAsStateWithLifecycle()
    val fresh by store.share.fresh.collectAsStateWithLifecycle()
    val sending by store.share.sending.collectAsStateWithLifecycle()
    val said by store.share.said.collectAsStateWithLifecycle()
    var draft by rememberSaveable { mutableStateOf("") }
    val pick = rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) { uris -> store.share.send(uris) }
    LaunchedEffect(Unit) {
        while (true) {
            store.foreground.first { it }
            runCatching { store.share.refresh() }
            delay(15_000)
        }
    }
    DisposableEffect(Unit) { onDispose { store.share.disarm() } }
    val live = reachable && fresh
    val now = System.currentTimeMillis()
    Column(modifier = Modifier.fillMaxSize()) {
        ScreenHeader("share", reachable, onCollapse)
        Banner(reachable)
        LazyColumn(
            modifier = Modifier.weight(1f).fillMaxWidth(),
            contentPadding = PaddingValues(start = 10.dp, end = 10.dp, top = 2.dp, bottom = 12.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            status(said, sending, stale = !fresh && received != null) { store.share.said.value = null }
            section("received", received, "nobody sent anything to share.mvr.ac", { ShareStore.receivedKey(it.id) }) { ReceivedRow(store, it, now, live) }
            section("my links", links, "no public links", { it.key }) { LinkRow(store, it, now, live) }
        }
        PromptBar(
            value = draft,
            onChange = { draft = it },
            onSend = {
                store.share.paste(draft)
                draft = ""
            },
            placeholder = "text for a public link",
            enabled = reachable,
            leading = { PickButton(reachable && sending == null) { pick.launch(arrayOf("*/*")) } },
        )
        Notice(store, Modifier.padding(horizontal = 14.dp, vertical = 10.dp))
    }
}
