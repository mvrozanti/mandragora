package ac.mvr.phone.ui

import android.text.format.DateUtils
import android.text.format.Formatter
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.DragHandle
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.ui.platform.LocalContext
import ac.mvr.phone.inbox.InboxService
import sh.calvin.reorderable.ReorderableColumn
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.unit.dp
import ac.mvr.phone.state.MirrorStatus
import ac.mvr.phone.state.Store
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import kotlinx.coroutines.launch

private val CARD_NAMES = mapOf(
    "music" to "music",
    "inbox" to "inbox",
    "mail" to "mail",
    "money" to "money",
    "hub" to "hub",
    "code" to "code",
    "ask" to "ask · the local model",
    "voice" to "voice · speech to text",
    "plugin" to "plugin · the private service on the desktop",
    "watch" to "watch",
    "share" to "share · share.mvr.ac",
    "clipboard" to "clipboard",
    "panic" to "panic",
    "gpu" to "gpu · vram and who holds it",
    "power" to "power · reboot or power off the desktop",
)

@Composable
fun SettingsScreen(store: Store, onCollapse: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val reachable by store.reachable.collectAsStateWithLifecycle()
    val order by store.prefs.cardOrder.collectAsStateWithLifecycle()
    val disabled by store.prefs.disabledCards.collectAsStateWithLifecycle()
    val autoplay by store.prefs.autoplaySkip.collectAsStateWithLifecycle()
    val squash by store.prefs.squashCalls.collectAsStateWithLifecycle()
    val hideClosed by store.prefs.hideClosed.collectAsStateWithLifecycle()
    val listen by store.prefs.inboxListen.collectAsStateWithLifecycle()
    val forward by store.inbox.forward.collectAsStateWithLifecycle()
    val mirror by store.prefs.clipboardMirror.collectAsStateWithLifecycle()
    val context = LocalContext.current
    Column(modifier = Modifier.fillMaxSize()) {
        ScreenHeader("settings", reachable, onCollapse)
        Column(
            modifier = Modifier.weight(1f).fillMaxWidth().verticalScroll(rememberScrollState()).padding(horizontal = 14.dp).padding(bottom = 12.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            AuditSection(store)
            Column(
                modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(20.dp)).background(scheme.surfaceContainerLow).padding(horizontal = 16.dp, vertical = 14.dp),
                verticalArrangement = Arrangement.spacedBy(4.dp),
            ) {
                Label("home cards · hold a card to drag it")
                ReorderableColumn(
                    list = order,
                    onSettle = { from, to -> store.prefs.setCardOrder(reordered(order, from, to)) },
                    modifier = Modifier.fillMaxWidth(),
                    verticalArrangement = Arrangement.spacedBy(4.dp),
                ) { _, card, isDragging ->
                    key(card) {
                        ReorderableItem {
                            val on = card !in disabled
                            Row(modifier = Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                                Row(
                                    modifier = Modifier.weight(1f).longPressDraggableHandle(),
                                    verticalAlignment = Alignment.CenterVertically,
                                ) {
                                    Icon(
                                        Icons.Filled.DragHandle,
                                        contentDescription = "drag $card",
                                        tint = if (isDragging) scheme.primary else scheme.outline,
                                        modifier = Modifier.size(24.dp),
                                    )
                                    Spacer(Modifier.width(6.dp))
                                    Text(
                                        CARD_NAMES[card] ?: card,
                                        style = MaterialTheme.typography.bodyLarge,
                                        color = if (on) scheme.onSurface else scheme.outline,
                                    )
                                }
                                Switch(checked = on, onCheckedChange = { store.prefs.setCardDisabled(card, !it) })
                            }
                        }
                    }
                }
                Label("off hides the card; the update line always comes first")
            }
            Column(
                modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(20.dp)).background(scheme.surfaceContainerLow).padding(horizontal = 16.dp, vertical = 14.dp),
                verticalArrangement = Arrangement.spacedBy(4.dp),
            ) {
                Label("alerts")
                Row(modifier = Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text("listen in the background", style = MaterialTheme.typography.bodyLarge)
                        Label(if (listen) "desktop alerts arrive as notifications" else "alerts wait in the inbox until the app opens")
                    }
                    Switch(checked = listen, onCheckedChange = {
                        store.prefs.setInboxListen(it)
                        InboxService.sync(context)
                        store.scope.launch { runCatching { store.audit.refresh() } }
                    })
                }
                Row(modifier = Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text("phone notifications on the desktop", style = MaterialTheme.typography.bodyLarge)
                        Label(forwardDetail(forward))
                    }
                    Switch(checked = forward == true, enabled = forward != null, onCheckedChange = { store.inbox.setForward(it) })
                }
            }
            MailSection(store)
            Column(
                modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(20.dp)).background(scheme.surfaceContainerLow).padding(horizontal = 16.dp, vertical = 14.dp),
                verticalArrangement = Arrangement.spacedBy(4.dp),
            ) {
                Label("music")
                Row(modifier = Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text("next and prev start playback", style = MaterialTheme.typography.bodyLarge)
                        Label(if (autoplay) "a skip while paused plays the new song" else "a skip while paused stays paused")
                    }
                    Switch(checked = autoplay, onCheckedChange = { store.prefs.setAutoplaySkip(it) })
                }
            }
            Column(
                modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(20.dp)).background(scheme.surfaceContainerLow).padding(horizontal = 16.dp, vertical = 14.dp),
                verticalArrangement = Arrangement.spacedBy(4.dp),
            ) {
                Label("code")
                Row(modifier = Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text("squash call chains", style = MaterialTheme.typography.bodyLarge)
                        Label(if (squash) "two or more calls in a row show as one line; tap it to open" else "every command, skill and edit gets its own line")
                    }
                    Switch(checked = squash, onCheckedChange = { store.prefs.setSquashCalls(it) })
                }
                Row(modifier = Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text("hide closed sessions", style = MaterialTheme.typography.bodyLarge)
                        Label(if (hideClosed) "the sessions screen opens on the open ones" else "the sessions screen opens on every session")
                    }
                    Switch(checked = hideClosed, onCheckedChange = { store.prefs.setHideClosed(it) })
                }
            }
            PhotosSection(store)
            MusicSection(store)
            Column(
                modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(20.dp)).background(scheme.surfaceContainerLow).padding(horizontal = 16.dp, vertical = 14.dp),
                verticalArrangement = Arrangement.spacedBy(4.dp),
            ) {
                Label("clipboard")
                Row(modifier = Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text("mirror the desktop into this phone", style = MaterialTheme.typography.bodyLarge)
                        Label(if (mirror) "the phone's clipboard follows the desktop's while the app is open" else "off · the clipboard screen still reads and sets it by hand")
                    }
                    Switch(checked = mirror, onCheckedChange = { store.prefs.setClipboardMirror(it) })
                }
            }
        }
        Notice(store, Modifier.padding(horizontal = 14.dp, vertical = 10.dp))
    }
}

@Composable
private fun PhotosSection(store: Store) {
    val scheme = MaterialTheme.colorScheme
    val context = LocalContext.current
    val allowed by store.photos.allowed.collectAsStateWithLifecycle()
    val contact by store.photos.lastContactMs.collectAsStateWithLifecycle()
    val moved by store.photos.moved.collectAsStateWithLifecycle()
    val detail = when {
        !allowed -> "off · the switch opens Android's all files access for this app"
        contact == 0L -> "on · not in touch with the desktop yet"
        else -> "on · last in touch ${DateUtils.getRelativeTimeSpanString(contact)}" + if (moved > 0) " · $moved moved off the phone" else ""
    }
    Column(
        modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(20.dp)).background(scheme.surfaceContainerLow).padding(horizontal = 16.dp, vertical = 14.dp),
        verticalArrangement = Arrangement.spacedBy(4.dp),
    ) {
        Label("photos")
        Row(modifier = Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Column(modifier = Modifier.weight(1f)) {
                Text("the desktop reaches photos and videos", style = MaterialTheme.typography.bodyLarge)
                Label(detail)
            }
            Switch(checked = allowed, onCheckedChange = { context.startActivity(store.photos.accessSettings()) })
        }
        Label("it copies what it asks for, checks the copy, and only then deletes it here")
    }
}

@Composable
private fun MusicSection(store: Store) {
    val scheme = MaterialTheme.colorScheme
    val context = LocalContext.current
    val allowed by store.photos.allowed.collectAsStateWithLifecycle()
    val status by store.music.status.collectAsStateWithLifecycle()
    val detail = musicDetail(allowed, status, Formatter.formatShortFileSize(context, status.leftBytes))
    Column(
        modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(20.dp)).background(scheme.surfaceContainerLow).padding(horizontal = 16.dp, vertical = 14.dp),
        verticalArrangement = Arrangement.spacedBy(4.dp),
    ) {
        Label("music")
        Text("the desktop's library, kept on this phone", style = MaterialTheme.typography.bodyLarge)
        Label(detail)
        Label("over Wi-Fi, about once an hour; a song the desktop deletes leaves the phone too, and nothing else in Music is touched")
    }
}

private fun forwardDetail(on: Boolean?): String = when (on) {
    null -> "waiting for the desktop"
    true -> "on · the desktop bell's middle-click too"
    false -> "off · the desktop bell's middle-click too"
}

private fun musicDetail(allowed: Boolean, status: MirrorStatus, left: String): String {
    val checked = if (status.doneAtMs > 0) " · checked ${DateUtils.getRelativeTimeSpanString(status.doneAtMs)}" else ""
    return when {
        !allowed -> "off · it needs all files access, the switch above"
        status.error != null -> "stopped · ${status.error}"
        status.total == 0 -> if (status.running) "copying for the first time" else "waits for Wi-Fi"
        status.have < status.total -> "${status.have} of ${status.total} files · $left to go" + if (status.running) " · copying" else ""
        else -> "all ${status.total} files$checked"
    }
}

private fun reordered(order: List<String>, from: Int, to: Int): List<String> {
    if (from == to || from !in order.indices || to !in order.indices) return order
    val next = order.toMutableList()
    next.add(to, next.removeAt(from))
    return next
}
