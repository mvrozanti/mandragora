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
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import ac.mvr.phone.logic.dayLabel
import ac.mvr.phone.logic.mailRows
import ac.mvr.phone.logic.mailWhen
import ac.mvr.phone.logic.quoteText
import ac.mvr.phone.logic.replySubject
import ac.mvr.phone.logic.visibleMessages
import ac.mvr.phone.net.MailMessage
import ac.mvr.phone.net.MailMessageDetail
import ac.mvr.phone.state.Store
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId

@Composable
fun MailScreen(store: Store, onCollapse: () -> Unit) {
    val reachable by store.reachable.collectAsStateWithLifecycle()
    val detail by store.mail.detail.collectAsStateWithLifecycle()
    var mode by rememberSaveable { mutableStateOf("list") }
    var openId by rememberSaveable { mutableStateOf<String?>(null) }

    LaunchedEffect(Unit) {
        store.mail.refresh()
        store.mail.pendingOpen.value?.let { id ->
            store.mail.pendingOpen.value = null
            openId = id
            mode = "message"
        }
    }

    when (mode) {
        "message" -> MailMessageView(store, openId, onBack = { mode = "list" }, onReply = { mode = "compose" })
        "compose" -> MailComposer(
            store,
            replyTo = detail,
            onBack = { mode = if (openId == null) "list" else "message" },
            onSent = { mode = if (openId == null) "list" else "message" },
        )
        else -> MailList(
            store,
            reachable,
            onCollapse,
            onOpen = { openId = it.id; mode = "message" },
            onCompose = { mode = "compose" },
        )
    }
    Notice(store, Modifier.fillMaxWidth().padding(horizontal = 14.dp, vertical = 8.dp))
}

@Composable
private fun MailList(store: Store, reachable: Boolean, onCollapse: () -> Unit, onOpen: (MailMessage) -> Unit, onCompose: () -> Unit) {
    val state by store.mail.state.collectAsStateWithLifecycle()
    val selected by store.prefs.mailFolders.collectAsStateWithLifecycle()
    val scheme = MaterialTheme.colorScheme
    val now = remember { System.currentTimeMillis() }
    val zone = remember { ZoneId.systemDefault() }
    val today = remember { Instant.ofEpochMilli(now).atZone(zone).toLocalDate() }
    val messages = remember(state, selected) { state?.visibleMessages(selected).orEmpty() }
    val rows = remember(messages, zone) { mailRows(messages, zone) }
    val blocked = state?.needsAuth == true || !reachable
    val needsAuth = state?.needsAuth == true

    Column(modifier = Modifier.fillMaxSize()) {
        ScreenHeader("mail", reachable, onCollapse)
        Banner(reachable)
        Box(modifier = Modifier.weight(1f).fillMaxWidth()) {
            if (state == null || (messages.isEmpty() && !needsAuth)) {
                Box(modifier = Modifier.fillMaxSize().padding(18.dp), contentAlignment = Alignment.TopStart) {
                    Label(if (state == null) "waiting for the desktop" else "no mail")
                }
            } else {
                LazyColumn(
                    modifier = Modifier.fillMaxSize(),
                    contentPadding = PaddingValues(start = 14.dp, end = 14.dp, top = 2.dp, bottom = 12.dp),
                    verticalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    if (needsAuth) item(key = "auth") { Section("sign in on desktop") }
                    if (rows.unread.isNotEmpty()) {
                        item(key = "unread") { Section("${rows.unread.size} unread") }
                        items(rows.unread, key = { it.id }) { MailRow(it, today, zone, true) { onOpen(it) } }
                    }
                    rows.days.forEach { (day, list) ->
                        item(key = "day-$day") { Section(dayLabel(day, today)) }
                        items(list, key = { it.id }) { MailRow(it, today, zone, false) { onOpen(it) } }
                    }
                }
            }
        }
        Row(
            modifier = Modifier.fillMaxWidth().padding(horizontal = 14.dp, vertical = 10.dp),
            horizontalArrangement = Arrangement.End,
        ) {
            ActionChip("compose", if (blocked) scheme.surfaceContainerHigh else scheme.primaryContainer, if (blocked) scheme.outline else scheme.onPrimaryContainer) {
                if (!blocked) onCompose()
            }
        }
    }
}

@Composable
private fun MailRow(message: MailMessage, today: LocalDate, zone: ZoneId, loud: Boolean, onOpen: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(12.dp))
            .background(scheme.surfaceContainerLow)
            .clickable(onClick = onOpen)
            .padding(horizontal = 12.dp, vertical = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        if (loud) Box(modifier = Modifier.size(7.dp).clip(CircleShape).background(scheme.primary))
        Column(modifier = Modifier.weight(1f)) {
            Text(
                message.from.ifBlank { "(no sender)" },
                style = MaterialTheme.typography.bodyMedium,
                fontWeight = if (loud) FontWeight.SemiBold else FontWeight.Normal,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalAlignment = Alignment.CenterVertically) {
                Text(
                    message.subject,
                    style = MaterialTheme.typography.bodySmall,
                    color = if (loud) scheme.onSurface else scheme.onSurfaceVariant,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.weight(1f, fill = false),
                )
                if (message.folder != "INBOX") Text(message.folder, style = MaterialTheme.typography.labelSmall, color = scheme.outline, maxLines = 1)
            }
        }
        Text(mailWhen(message.date, today, zone), style = MaterialTheme.typography.labelMedium, color = scheme.outline)
    }
}

@Composable
private fun MailMessageView(store: Store, id: String?, onBack: () -> Unit, onReply: () -> Unit) {
    val detail by store.mail.detail.collectAsStateWithLifecycle()
    val reachable by store.reachable.collectAsStateWithLifecycle()
    val scheme = MaterialTheme.colorScheme
    val zone = remember { ZoneId.systemDefault() }

    LaunchedEffect(id) { if (id != null) store.mail.open(id) }

    Column(modifier = Modifier.fillMaxSize()) {
        ScreenHeader("mail", reachable, onCollapse = onBack)
        when {
            id == null -> Label("no message")
            detail == null || detail?.id != id -> Box(modifier = Modifier.weight(1f).fillMaxWidth().padding(18.dp)) { Label("opening…") }
            else -> {
                val message = detail!!
                Column(
                    modifier = Modifier.weight(1f).fillMaxWidth().verticalScroll(rememberScrollState()).padding(horizontal = 16.dp, vertical = 4.dp),
                    verticalArrangement = Arrangement.spacedBy(6.dp),
                ) {
                    Text(message.from.ifBlank { "(no sender)" }, style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.SemiBold)
                    if (message.to.isNotBlank()) Text("to ${message.to}", style = MaterialTheme.typography.bodySmall, color = scheme.onSurfaceVariant)
                    Text(message.subject, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold)
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        val day = Instant.ofEpochMilli((message.date * 1000).toLong()).atZone(zone).toLocalDate()
                        Label(dayLabel(day, LocalDate.now(zone)))
                        if (message.folder != "INBOX") Label(message.folder)
                    }
                    Text(message.text, style = MaterialTheme.typography.bodyMedium)
                }
            }
        }
        Row(modifier = Modifier.fillMaxWidth().padding(horizontal = 14.dp, vertical = 10.dp), horizontalArrangement = Arrangement.End) {
            ActionChip("reply", scheme.primaryContainer, scheme.onPrimaryContainer, onReply)
        }
    }
}

@Composable
private fun MailComposer(store: Store, replyTo: MailMessageDetail?, onBack: () -> Unit, onSent: () -> Unit) {
    val reachable by store.reachable.collectAsStateWithLifecycle()
    val sending by store.mail.sending.collectAsStateWithLifecycle()
    val sendError by store.mail.sendError.collectAsStateWithLifecycle()
    val scheme = MaterialTheme.colorScheme
    var to by rememberSaveable { mutableStateOf(replyTo?.from ?: "") }
    var subject by rememberSaveable { mutableStateOf(replyTo?.let { replySubject(it.subject) } ?: "") }
    var body by rememberSaveable { mutableStateOf(replyTo?.let { "\n\n" + quoteText(it.from, it.text) } ?: "") }
    val canSend = to.isNotBlank() && body.isNotBlank() && !sending && reachable

    Column(modifier = Modifier.fillMaxSize().imePadding()) {
        ScreenHeader("mail", reachable, onCollapse = onBack)
        Column(modifier = Modifier.weight(1f).fillMaxWidth().padding(horizontal = 14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedTextField(to, { to = it }, label = { Text("to") }, modifier = Modifier.fillMaxWidth(), singleLine = true)
            OutlinedTextField(subject, { subject = it }, label = { Text("subject") }, modifier = Modifier.fillMaxWidth(), singleLine = true)
            OutlinedTextField(body, { body = it }, label = { Text("body") }, modifier = Modifier.fillMaxWidth().weight(1f))
        }
        Row(modifier = Modifier.fillMaxWidth().padding(horizontal = 14.dp, vertical = 10.dp), horizontalArrangement = Arrangement.End) {
            ActionChip(
                if (sending) "sending…" else "send",
                if (canSend) scheme.primaryContainer else scheme.surfaceContainerHigh,
                if (canSend) scheme.onPrimaryContainer else scheme.outline,
            ) {
                if (canSend) store.mail.send(to.trim(), subject.trim(), body.trim(), onSent)
            }
        }
        sendError?.let { Label(it, Modifier.padding(horizontal = 14.dp), scheme.error) }
    }
}

@Composable
internal fun MailSection(store: Store) {
    val scheme = MaterialTheme.colorScheme
    val notify by store.prefs.mailNotify.collectAsStateWithLifecycle()
    val selected by store.prefs.mailFolders.collectAsStateWithLifecycle()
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
                Text("mail widget shows", style = MaterialTheme.typography.bodyLarge)
                Label(selected.joinToString(", ") { it })
            }
            Text(if (expanded) "▾" else "▸", color = scheme.outline)
        }
        if (expanded) {
            LaunchedEffect(Unit) { store.mail.refresh() }
            val folders = state?.folders ?: emptyList()
            if (folders.isEmpty()) Label("waiting for the desktop")
            folders.forEach { folder ->
                val locked = folder.name == "INBOX"
                Row(modifier = Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    Column(modifier = Modifier.weight(1f)) {
                        Text(folder.name, style = MaterialTheme.typography.bodyMedium, color = if (locked) scheme.outline else scheme.onSurface)
                        if (folder.unread > 0) Label("${folder.unread} unread")
                    }
                    Switch(
                        checked = locked || folder.name in selected,
                        enabled = !locked,
                        onCheckedChange = { on ->
                            val next = selected.toMutableSet().apply { if (on) add(folder.name) else remove(folder.name) }
                            store.prefs.setMailFolders(next)
                        },
                    )
                }
            }
            Label("inbox always counts")
        }
    }
}
