package ac.mvr.phone.ui

import androidx.activity.compose.BackHandler
import androidx.compose.animation.core.animate
import androidx.compose.animation.core.spring
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.Orientation
import androidx.compose.foundation.gestures.draggable
import androidx.compose.foundation.gestures.rememberDraggableState
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material.icons.filled.ExpandMore
import androidx.compose.material.icons.filled.Menu
import androidx.compose.material3.DrawerValue
import androidx.compose.material3.FloatingActionButton
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalDrawerSheet
import androidx.compose.material3.ModalNavigationDrawer
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.rememberDrawerState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.dp
import ac.mvr.phone.logic.dayLabel
import ac.mvr.phone.logic.mailDay
import ac.mvr.phone.logic.mailRows
import ac.mvr.phone.logic.mailWhen
import ac.mvr.phone.logic.quoteText
import ac.mvr.phone.logic.replyAllRecipients
import ac.mvr.phone.logic.replySubject
import ac.mvr.phone.logic.senderName
import ac.mvr.phone.net.MAIL_INBOX
import ac.mvr.phone.net.MailImage
import ac.mvr.phone.net.MailMessage
import ac.mvr.phone.net.MailMessageDetail
import ac.mvr.phone.play.Artwork
import ac.mvr.phone.state.Store
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import kotlinx.coroutines.launch
import java.time.LocalDate
import java.time.ZoneId
import kotlin.math.roundToInt

@Composable
fun MailScreen(store: Store, onCollapse: () -> Unit) {
    val reachable by store.reachable.collectAsStateWithLifecycle()
    val detail by store.mail.detail.collectAsStateWithLifecycle()
    val pending by store.mail.pendingOpen.collectAsStateWithLifecycle()
    var mode by rememberSaveable { mutableStateOf("list") }
    var openId by rememberSaveable { mutableStateOf<String?>(null) }
    val drawerState = rememberDrawerState(DrawerValue.Closed)
    val scope = rememberCoroutineScope()
    val back = { mode = when (mode) { "reply", "reply-all", "move" -> "message"; else -> "list" } }

    LaunchedEffect(Unit) { store.mail.refresh() }
    LaunchedEffect(pending) {
        openId = pending ?: return@LaunchedEffect
        mode = "message"
        store.mail.pendingOpen.value = null
    }
    BackHandler(enabled = mode != "list") { back() }

    ModalNavigationDrawer(
        drawerState = drawerState,
        drawerContent = {
            ModalDrawerSheet(drawerContainerColor = MaterialTheme.colorScheme.surfaceContainerLow) {
                FolderList(store, heading = "folders", onPick = { store.mail.show(it); scope.launch { drawerState.close() } })
            }
        },
    ) {
        Column(modifier = Modifier.fillMaxSize()) {
            Box(modifier = Modifier.weight(1f)) {
                when (mode) {
                    "message" -> MailMessageView(store, openId, reachable, back, { mode = "reply" }, { mode = "reply-all" }, { mode = "move" })
                    "move" -> MoveScreen(store, openId, onBack = back)
                    "reply" -> MailComposer(store, detail?.takeIf { it.id == openId }, reachable, back, back, replyAll = false)
                    "reply-all" -> MailComposer(store, detail?.takeIf { it.id == openId }, reachable, back, back, replyAll = true)
                    "compose" -> MailComposer(store, null, reachable, back, back, replyAll = false)
                    else -> MailList(store, reachable, onCollapse, { scope.launch { drawerState.open() } }, { openId = it.id; mode = "message" }, { mode = "compose" })
                }
            }
            Notice(store, Modifier.fillMaxWidth().padding(horizontal = 14.dp, vertical = 8.dp))
        }
    }
}

@Composable
private fun MailHeader(title: String, reachable: Boolean, onMenu: () -> Unit, onCollapse: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    Row(modifier = Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 6.dp), verticalAlignment = Alignment.CenterVertically) {
        Row(
            modifier = Modifier.clip(RoundedCornerShape(12.dp)).clickable(onClick = onCollapse).padding(horizontal = 6.dp, vertical = 6.dp),
            horizontalArrangement = Arrangement.spacedBy(4.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Icon(Icons.Filled.ExpandMore, "home", modifier = Modifier.size(24.dp))
            Text(title, style = MaterialTheme.typography.titleLarge)
        }
        Spacer(Modifier.weight(1f))
        Icon(Icons.Filled.Menu, "folders", tint = scheme.onSurface, modifier = Modifier.size(42.dp).clip(CircleShape).clickable(onClick = onMenu).padding(9.dp))
        Reachability(reachable)
    }
}

@Composable
private fun MailList(store: Store, reachable: Boolean, onCollapse: () -> Unit, onOpenDrawer: () -> Unit, onOpen: (MailMessage) -> Unit, onCompose: () -> Unit) {
    val state by store.mail.state.collectAsStateWithLifecycle()
    val trashing by store.mail.trashing.collectAsStateWithLifecycle()
    val zone = remember { ZoneId.systemDefault() }
    val today = LocalDate.now(zone)
    val rows = remember(state) { mailRows(state?.messages.orEmpty(), zone) }
    val folder = state?.folder ?: MAIL_INBOX

    Column(modifier = Modifier.fillMaxSize()) {
        MailHeader(if (folder == MAIL_INBOX) "mail" else "mail · $folder", reachable, onOpenDrawer, onCollapse)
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
                items(rows.unread, key = { it.id }) { m -> MailRow(m, mailWhen(m.date, today, zone), true, trashing, store, onOpen) }
            }
            rows.days.forEach { (day, list) ->
                item(key = "day-$day") { Section(dayLabel(day, today)) }
                items(list, key = { it.id }) { m -> MailRow(m, mailWhen(m.date, day, zone), false, trashing, store, onOpen) }
            }
        }
        Row(modifier = Modifier.fillMaxWidth().padding(14.dp), horizontalArrangement = Arrangement.End) {
            FloatingActionButton(
                onClick = { if (reachable) onCompose() },
                containerColor = if (reachable) MaterialTheme.colorScheme.primaryContainer else MaterialTheme.colorScheme.surfaceContainerHigh,
                contentColor = if (reachable) MaterialTheme.colorScheme.onPrimaryContainer else MaterialTheme.colorScheme.outline,
            ) {
                Icon(Icons.Filled.Edit, "compose")
            }
        }
    }
}

@Composable
private fun MailRow(message: MailMessage, time: String, loud: Boolean, trashing: Map<String, Long>, store: Store, onOpen: (MailMessage) -> Unit) {
    val until = trashing[message.id]
    if (until != null) {
        GraceRow(senderName(message.from), "moving to Deleted", null, until) { store.mail.undoTrash(message.id) }
        return
    }
    SwipeToTrash(onTrash = { store.mail.trash(message.id) }) { MailLine(message, time, loud) { onOpen(message) } }
}

@Composable
private fun MailLine(message: MailMessage, time: String, loud: Boolean, onOpen: () -> Unit) {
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
private fun SwipeToTrash(onTrash: () -> Unit, content: @Composable () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val haptic = LocalHapticFeedback.current
    val density = LocalDensity.current
    var width by remember { mutableIntStateOf(0) }
    var drag by remember { mutableFloatStateOf(0f) }
    val reach = width * 0.4f
    val armed = reach > 0f && -drag >= reach
    LaunchedEffect(armed) { if (armed) haptic.performHapticFeedback(HapticFeedbackType.LongPress) }
    Box(modifier = Modifier.fillMaxWidth().onSizeChanged { width = it.width }) {
        if (drag < 0f) {
            val tint = if (armed) scheme.onError else scheme.onErrorContainer
            Box(
                modifier = Modifier.matchParentSize().padding(start = with(density) { (width + drag).coerceAtLeast(0f).toDp() }).clip(RoundedCornerShape(12.dp))
                    .background(if (armed) scheme.error else scheme.errorContainer),
                contentAlignment = Alignment.CenterEnd,
            ) {
                Row(modifier = Modifier.padding(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(6.dp), verticalAlignment = Alignment.CenterVertically) {
                    Icon(Icons.Filled.Delete, null, tint = tint, modifier = Modifier.size(18.dp))
                    Text(if (armed) "let go to trash" else "trash", style = MaterialTheme.typography.labelLarge, color = tint, maxLines = 1)
                }
            }
        }
        Box(
            modifier = Modifier.offset { IntOffset(drag.roundToInt(), 0) }.draggable(
                orientation = Orientation.Horizontal,
                state = rememberDraggableState { delta -> drag = (drag + delta).coerceIn(-width.toFloat(), 0f) },
                onDragStopped = { velocity ->
                    if (-drag >= reach || (velocity < -2400f && -drag > reach / 3)) onTrash()
                    animate(drag, 0f, animationSpec = spring(dampingRatio = 0.8f, stiffness = 500f)) { value, _ -> drag = value }
                },
            ),
        ) { content() }
    }
}

@Composable
private fun MailMessageView(store: Store, id: String?, reachable: Boolean, onBack: () -> Unit, onReply: () -> Unit, onReplyAll: () -> Unit, onMove: () -> Unit) {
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
                Text(message.from, style = MaterialTheme.typography.bodyMedium, fontWeight = FontWeight.SemiBold)
                Text("to ${message.to.ifBlank { "—" }}", style = MaterialTheme.typography.bodyMedium, color = scheme.onSurfaceVariant)
                if (message.cc.isNotBlank()) Text("cc ${message.cc}", style = MaterialTheme.typography.bodyMedium, color = scheme.onSurfaceVariant)
                Label(dayLabel(mailDay(message.date, zone), LocalDate.now(zone)))
                SelectionContainer(modifier = Modifier.padding(top = 10.dp)) {
                    if (message.text.isNotBlank()) {
                        Text(message.text, style = MaterialTheme.typography.bodyLarge)
                    } else if (message.images.isEmpty()) {
                        Text("this message has no text", style = MaterialTheme.typography.bodyLarge)
                    }
                }
                if (message.images.isNotEmpty()) {
                    MailImages(store, message.id, message.images)
                }
            }
        }
        Row(
            modifier = Modifier.fillMaxWidth().padding(horizontal = 14.dp, vertical = 4.dp),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            ActionChip("reply", scheme.primaryContainer, scheme.onPrimaryContainer, onReply)
            ActionChip("reply all", scheme.surfaceContainerHigh, scheme.onSurface, onReplyAll)
            Spacer(Modifier.weight(1f))
            ActionChip("move", scheme.surfaceContainerHigh, scheme.onSurfaceVariant, onMove)
        }
    }
}

@Composable
private fun MailImages(store: Store, id: String, images: List<MailImage>) {
    Column(
        modifier = Modifier.fillMaxWidth().padding(top = 10.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        images.forEach { image -> MailImageItem(store, id, image) }
    }
}

@Composable
private fun MailImageItem(store: Store, id: String, image: MailImage) {
    val scheme = MaterialTheme.colorScheme
    var bitmap by remember(id, image.part) { mutableStateOf<ImageBitmap?>(null) }
    var failed by remember(id, image.part) { mutableStateOf(false) }

    LaunchedEffect(id, image.part) {
        val bytes = runCatching { store.bridge.mailImage(id, image.part) }.getOrNull()
        bitmap = bytes?.let { Artwork.decode(it, 1600)?.asImageBitmap() }
        failed = bytes != null && bitmap == null
    }

    val shown = bitmap
    when {
        shown != null -> Image(
            shown,
            contentDescription = image.name.ifBlank { image.cid.ifBlank { "image" } },
            contentScale = ContentScale.FillWidth,
            modifier = Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(12.dp))
                .aspectRatio(shown.width.toFloat() / shown.height),
        )
        failed -> Text("image did not open", style = MaterialTheme.typography.bodySmall, color = scheme.outline)
        else -> Box(modifier = Modifier.fillMaxWidth().height(160.dp).clip(RoundedCornerShape(12.dp)).background(scheme.surfaceContainerLow))
    }
    if (image.disposition == "attachment" && image.name.isNotBlank()) {
        Text(image.name, style = MaterialTheme.typography.labelMedium, color = scheme.onSurfaceVariant)
    }
}

@Composable
private fun MailComposer(store: Store, replyTo: MailMessageDetail?, reachable: Boolean, onBack: () -> Unit, onSent: () -> Unit, replyAll: Boolean) {
    val sending by store.mail.sending.collectAsStateWithLifecycle()
    val sendError by store.mail.sendError.collectAsStateWithLifecycle()
    var to by rememberSaveable { mutableStateOf(replyTo?.let { if (replyAll) replyAllRecipients(it) else it.replyTo }.orEmpty()) }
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
private fun BottomAction(text: String, enabled: Boolean, onTap: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    Row(modifier = Modifier.fillMaxWidth().padding(horizontal = 14.dp, vertical = 4.dp), horizontalArrangement = Arrangement.End) {
        ActionChip(text, if (enabled) scheme.primaryContainer else scheme.surfaceContainerHigh, if (enabled) scheme.onPrimaryContainer else scheme.outline) {
            if (enabled) onTap()
        }
    }
}
