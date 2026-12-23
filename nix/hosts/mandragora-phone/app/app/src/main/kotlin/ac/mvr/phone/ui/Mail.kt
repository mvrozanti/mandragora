package ac.mvr.phone.ui

import androidx.activity.compose.BackHandler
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
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.RadioButton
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
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import ac.mvr.phone.logic.dayLabel
import ac.mvr.phone.logic.mailDay
import ac.mvr.phone.logic.mailRows
import ac.mvr.phone.logic.mailWhen
import ac.mvr.phone.logic.quoteText
import ac.mvr.phone.logic.replySubject
import ac.mvr.phone.logic.senderName
import ac.mvr.phone.net.MAIL_INBOX
import ac.mvr.phone.net.MailMessage
import ac.mvr.phone.net.MailMessageDetail
import ac.mvr.phone.state.Store
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import java.time.LocalDate
import java.time.ZoneId

@Composable
fun MailScreen(store: Store, onCollapse: () -> Unit) {
    val reachable by store.reachable.collectAsStateWithLifecycle()
    val detail by store.mail.detail.collectAsStateWithLifecycle()
    val pending by store.mail.pendingOpen.collectAsStateWithLifecycle()
    var mode by rememberSaveable { mutableStateOf("list") }
    var openId by rememberSaveable { mutableStateOf<String?>(null) }
    val back = {
        store.mail.forgetSendError()
        mode = if (mode == "reply") "message" else "list"
    }

    LaunchedEffect(Unit) { store.mail.refresh() }
    LaunchedEffect(pending) {
        openId = pending ?: return@LaunchedEffect
        mode = "message"
        store.mail.pendingOpen.value = null
    }
    BackHandler(enabled = mode != "list") { back() }

    Column(modifier = Modifier.fillMaxSize()) {
        Box(modifier = Modifier.weight(1f)) {
            when (mode) {
                "message" -> MailMessageView(store, openId, reachable, onBack = back, onReply = { mode = "reply" })
                "reply" -> MailComposer(store, detail?.takeIf { it.id == openId }, reachable, onBack = back, onSent = back)
                "compose" -> MailComposer(store, null, reachable, onBack = back, onSent = back)
                else -> MailList(store, reachable, onCollapse, onOpen = { openId = it.id; mode = "message" }, onCompose = { mode = "compose" })
            }
        }
        Notice(store, Modifier.fillMaxWidth().padding(horizontal = 14.dp, vertical = 8.dp))
    }
}

@Composable
private fun MailList(store: Store, reachable: Boolean, onCollapse: () -> Unit, onOpen: (MailMessage) -> Unit, onCompose: () -> Unit) {
    val state by store.mail.state.collectAsStateWithLifecycle()
    val zone = remember { ZoneId.systemDefault() }
    val today = LocalDate.now(zone)
    val rows = remember(state) { mailRows(state?.messages.orEmpty(), zone) }
    val folder = state?.folder ?: MAIL_INBOX

    Column(modifier = Modifier.fillMaxSize()) {
        ScreenHeader(if (folder == MAIL_INBOX) "mail" else "mail · $folder", reachable, onCollapse)
        Banner(reachable)
        LazyColumn(
            modifier = Modifier.weight(1f).fillMaxWidth(),
            contentPadding = PaddingValues(start = 14.dp, end = 14.dp, top = 2.dp, bottom = 12.dp),
            verticalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            if (state?.needsAuth == true) item(key = "auth") { Section("not syncing · sign in to hotmail on the desktop") }
            if (state?.messages.isNullOrEmpty()) item(key = "empty") { Section(if (state == null) "waiting for the desktop" else "nothing in this folder") }
            if (rows.unread.isNotEmpty()) {
                item(key = "unread") { Section("${rows.unread.size} unread") }
                items(rows.unread, key = { it.id }) { MailRow(it, mailWhen(it.date, today, zone), true) { onOpen(it) } }
            }
            rows.days.forEach { (day, list) ->
                item(key = "day-$day") { Section(dayLabel(day, today)) }
                items(list, key = { it.id }) { MailRow(it, mailWhen(it.date, day, zone), false) { onOpen(it) } }
            }
        }
        BottomAction("compose", enabled = reachable, onCompose)
    }
}

@Composable
private fun BottomAction(text: String, enabled: Boolean, onTap: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    Row(modifier = Modifier.fillMaxWidth().padding(horizontal = 14.dp, vertical = 4.dp), horizontalArrangement = Arrangement.End) {
        ActionChip(text, if (enabled) scheme.primaryContainer else scheme.surfaceContainerHigh, if (enabled) scheme.onPrimaryContainer else scheme.outline) {
            if (enabled) onTap()
        }
    }
}

@Composable
private fun MailRow(message: MailMessage, time: String, loud: Boolean, onOpen: () -> Unit) {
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
                senderName(message.from),
                style = MaterialTheme.typography.bodyMedium,
                fontWeight = if (loud) FontWeight.SemiBold else FontWeight.Normal,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
            Text(
                message.subject,
                style = MaterialTheme.typography.bodySmall,
                color = if (loud) scheme.onSurface else scheme.onSurfaceVariant,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
        }
        Text(time, style = MaterialTheme.typography.labelMedium, color = scheme.outline)
    }
}

@Composable
private fun MailMessageView(store: Store, id: String?, reachable: Boolean, onBack: () -> Unit, onReply: () -> Unit) {
    val detail by store.mail.detail.collectAsStateWithLifecycle()
    val error by store.mail.openError.collectAsStateWithLifecycle()
    val scheme = MaterialTheme.colorScheme
    val zone = remember { ZoneId.systemDefault() }
    val message = detail?.takeIf { it.id == id }

    LaunchedEffect(id) { if (id != null && message == null) store.mail.open(id) }

    Column(modifier = Modifier.fillMaxSize()) {
        ScreenHeader("mail", reachable, onCollapse = onBack)
        Column(
            modifier = Modifier.weight(1f).fillMaxWidth().verticalScroll(rememberScrollState()).padding(horizontal = 18.dp, vertical = 4.dp),
            verticalArrangement = Arrangement.spacedBy(6.dp),
        ) {
            if (message == null) {
                Text(error ?: "opening…", style = MaterialTheme.typography.bodyMedium, color = if (error != null) scheme.error else scheme.outline)
            } else {
                Text(message.subject, style = MaterialTheme.typography.titleLarge)
                Text(senderName(message.from), style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.SemiBold)
                Label("${dayLabel(mailDay(message.date, zone), LocalDate.now(zone))} · to ${senderName(message.to)}")
                SelectionContainer(modifier = Modifier.padding(top = 10.dp)) {
                    Text(message.text.ifBlank { "this message has no text" }, style = MaterialTheme.typography.bodyLarge)
                }
            }
        }
        BottomAction("reply", enabled = reachable && message != null, onReply)
    }
}

@Composable
private fun MailComposer(store: Store, replyTo: MailMessageDetail?, reachable: Boolean, onBack: () -> Unit, onSent: () -> Unit) {
    val sending by store.mail.sending.collectAsStateWithLifecycle()
    val sendError by store.mail.sendError.collectAsStateWithLifecycle()
    var to by rememberSaveable { mutableStateOf(replyTo?.replyTo.orEmpty()) }
    var subject by rememberSaveable { mutableStateOf(replyTo?.let { replySubject(it.subject) }.orEmpty()) }
    var body by rememberSaveable { mutableStateOf(replyTo?.let { quoteText(it, ZoneId.systemDefault()) }.orEmpty()) }
    val answers = rememberSaveable { replyTo?.id.orEmpty() }

    Column(modifier = Modifier.fillMaxSize()) {
        ScreenHeader(if (answers.isEmpty()) "new message" else "reply", reachable, onCollapse = onBack)
        Column(modifier = Modifier.weight(1f).fillMaxWidth().padding(horizontal = 14.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedTextField(to, { to = it }, label = { Text("to") }, modifier = Modifier.fillMaxWidth(), singleLine = true)
            OutlinedTextField(subject, { subject = it }, label = { Text("subject") }, modifier = Modifier.fillMaxWidth(), singleLine = true)
            OutlinedTextField(body, { body = it }, label = { Text("message") }, modifier = Modifier.fillMaxWidth().weight(1f))
        }
        sendError?.let {
            Text(it, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.error, modifier = Modifier.padding(horizontal = 18.dp, vertical = 4.dp))
        }
        BottomAction(if (sending) "sending…" else "send", enabled = reachable && !sending && to.isNotBlank() && body.isNotBlank()) {
            store.mail.send(to.trim(), subject.trim(), body.trim(), answers.ifEmpty { null }, onSent)
        }
    }
}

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
