package ac.mvr.phone.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.RadioButton
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.remember
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.unit.dp
import ac.mvr.phone.logic.MailFolderNode
import ac.mvr.phone.logic.mailFolderTree
import ac.mvr.phone.logic.senderName
import ac.mvr.phone.net.MAIL_INBOX
import ac.mvr.phone.state.Store
import androidx.lifecycle.compose.collectAsStateWithLifecycle

/** The home card: the folder it shows and how much of it is unread. */
@Composable
internal fun MailCard(store: Store, onOpen: (String) -> Unit) {
    val state by store.mail.state.collectAsStateWithLifecycle()
    val folder = state?.folder ?: MAIL_INBOX
    val unread = state?.unread ?: 0
    val subtitle = when {
        state == null -> "waiting for the desktop"
        state?.needsAuth == true -> "not syncing"
        unread > 0 -> "$unread unread"
        else -> folder
    }
    HomeCard(key = "mail", store = store, header = { expanded, onToggle -> CardHeader("mail", subtitle, expanded, onToggle) { onOpen("mail") } }) {
        val newest = state?.messages?.take(2).orEmpty()
        if (newest.isEmpty()) Label("nothing in this folder") else newest.forEach { Label("${senderName(it.from)} · ${it.subject}") }
    }
}

/** The list of folders, nested on the dot: for the drawer that switches folders and the sheet that picks a move target. */
@Composable
internal fun FolderList(store: Store, heading: String, onPick: (String) -> Unit) {
    val state by store.mail.state.collectAsStateWithLifecycle()
    val shown by store.prefs.mailFolder.collectAsStateWithLifecycle()
    val nodes = remember(state) { mailFolderTree(state?.folders.orEmpty()) }
    var expanded by remember { mutableStateOf(setOf<String>()) }
    Column(modifier = Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(vertical = 10.dp)) {
        if (heading.isNotEmpty()) Label(heading, Modifier.padding(start = 18.dp, bottom = 6.dp))
        if (nodes.isEmpty()) Label("waiting for the desktop", Modifier.padding(horizontal = 18.dp, vertical = 8.dp))
        nodes.forEach { node -> FolderNode(node, 0, shown, expanded, { expanded = if (it in expanded) expanded - it else expanded + it }, onPick) }
    }
}

@Composable
private fun FolderNode(node: MailFolderNode, depth: Int, shown: String, expanded: Set<String>, onToggle: (String) -> Unit, onPick: (String) -> Unit) {
    val hasChildren = node.children.isNotEmpty()
    Column {
        Row(
            modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(10.dp)).clickable {
                if (node.isFolder) onPick(node.folder) else if (hasChildren) onToggle(node.folder)
            }.padding(start = (18 + depth * 16).dp, end = 18.dp, top = 10.dp, bottom = 10.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            if (hasChildren) {
                Text(
                    if (node.folder in expanded) "▾" else "▸",
                    color = MaterialTheme.colorScheme.outline,
                    modifier = Modifier.clickable { onToggle(node.folder) }.padding(end = 8.dp),
                )
            } else {
                Spacer(Modifier.padding(start = 20.dp))
            }
            Text(
                node.name,
                style = MaterialTheme.typography.bodyLarge,
                color = if (node.folder == shown) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.onSurface,
                modifier = Modifier.weight(1f),
            )
            if (node.unread > 0) Label("${node.unread}")
        }
        if (hasChildren && node.folder in expanded) {
            node.children.forEach { child -> FolderNode(child, depth + 1, shown, expanded, onToggle, onPick) }
        }
    }
}

/** Move the open message into one of the folders. */
@Composable
internal fun MoveScreen(store: Store, id: String?, onBack: () -> Unit) {
    val reachable by store.reachable.collectAsStateWithLifecycle()
    Column(modifier = Modifier.fillMaxSize()) {
        ScreenHeader("move", reachable, onCollapse = onBack)
        Text(
            "move this message to",
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.outline,
            modifier = Modifier.padding(start = 18.dp, bottom = 4.dp),
        )
        Box(modifier = Modifier.weight(1f)) {
            FolderList(store, heading = "", onPick = { if (id != null) { store.mail.move(id, it); onBack() } })
        }
    }
}

/** The settings block: notify on new mail, and which folder the widget and screen show. */
@Composable
internal fun MailSection(store: Store) {
    val scheme = MaterialTheme.colorScheme
    val notify by store.prefs.mailNotify.collectAsStateWithLifecycle()
    val shown by store.prefs.mailFolder.collectAsStateWithLifecycle()
    val state by store.mail.state.collectAsStateWithLifecycle()
    var expanded by rememberSaveable { mutableStateOf(false) }
    Column(
        modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(20.dp)).background(scheme.surfaceContainerLow).padding(horizontal = 16.dp, vertical = 14.dp),
        verticalArrangement = Arrangement.spacedBy(4.dp),
    ) {
        Label("mail")
        Row(modifier = Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Column(modifier = Modifier.weight(1f)) {
                Text("notify on new mail", style = MaterialTheme.typography.bodyLarge)
                Label(if (notify) "one notification per batch" else "the widget still refreshes")
            }
            Switch(checked = notify, onCheckedChange = { store.prefs.setMailNotify(it) })
        }
        Row(modifier = Modifier.fillMaxWidth().clickable { expanded = !expanded }, verticalAlignment = Alignment.CenterVertically) {
            Column(modifier = Modifier.weight(1f)) {
                Text("mail shows", style = MaterialTheme.typography.bodyLarge)
                Label(if (shown == MAIL_INBOX) "the inbox" else shown)
            }
            Text(if (expanded) "▾" else "▸", color = scheme.outline)
        }
        if (expanded) {
            LaunchedEffect(Unit) { store.mail.refresh() }
            val folders = state?.folders ?: emptyList()
            if (folders.isEmpty()) Label("waiting for the desktop")
            folders.sortedBy { it.name != MAIL_INBOX }.forEach { folder ->
                Row(
                    modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(10.dp)).clickable {
                        store.mail.show(folder.name)
                        expanded = false
                    },
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    RadioButton(selected = folder.name == shown, onClick = null, modifier = Modifier.padding(vertical = 10.dp, horizontal = 6.dp))
                    Text(folder.name, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.weight(1f))
                    if (folder.unread > 0) Label("${folder.unread} unread")
                }
            }
        }
    }
}
