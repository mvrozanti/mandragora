package ac.mvr.phone.ui

import ac.mvr.phone.logic.BoxButton
import ac.mvr.phone.logic.DictationPhase
import ac.mvr.phone.logic.boxButton
import ac.mvr.phone.logic.ABORTED
import ac.mvr.phone.logic.DeskVoice
import ac.mvr.phone.logic.PHONE_VOICE
import ac.mvr.phone.logic.answeredOf
import ac.mvr.phone.logic.fileFolder
import ac.mvr.phone.logic.fileName
import ac.mvr.phone.logic.isSentFiles
import ac.mvr.phone.logic.sentCaption
import ac.mvr.phone.logic.sentFiles
import ac.mvr.phone.logic.Maker
import ac.mvr.phone.logic.makerOf
import ac.mvr.phone.logic.Shown
import ac.mvr.phone.logic.ShownCalls
import ac.mvr.phone.logic.ShownEntry
import ac.mvr.phone.logic.Stops
import ac.mvr.phone.logic.active
import ac.mvr.phone.logic.inBackground
import ac.mvr.phone.logic.said
import ac.mvr.phone.logic.Said
import ac.mvr.phone.logic.heldActions
import ac.mvr.phone.logic.slashMatches
import ac.mvr.phone.logic.slashPicked
import ac.mvr.phone.logic.slashQuery
import ac.mvr.phone.logic.dirMatches
import ac.mvr.phone.logic.tilde
import ac.mvr.phone.logic.replyPin
import ac.mvr.phone.logic.squashCalls
import ac.mvr.phone.logic.stoppedTurns
import ac.mvr.phone.logic.before
import ac.mvr.phone.logic.turnOpeners
import ac.mvr.phone.logic.deepseekValue
import ac.mvr.phone.logic.staleLabel
import ac.mvr.phone.logic.usageShare
import ac.mvr.phone.logic.usageValue
import ac.mvr.phone.logic.usageCritical
import java.time.ZoneId
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Mic
import androidx.compose.runtime.DisposableEffect
import androidx.compose.ui.platform.LocalContext
import androidx.core.content.ContextCompat
import android.Manifest
import android.content.pm.PackageManager
import ac.mvr.phone.play.Voice
import java.io.File
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.animation.core.animate
import androidx.compose.animation.core.spring
import androidx.compose.foundation.gestures.Orientation
import androidx.compose.foundation.gestures.draggable
import androidx.compose.foundation.gestures.rememberDraggableState
import androidx.compose.foundation.layout.offset
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.ui.unit.IntOffset
import kotlin.math.roundToInt

import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.runtime.snapshotFlow
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.withFrameNanos
import androidx.compose.foundation.interaction.DragInteraction
import kotlinx.coroutines.flow.first
import androidx.compose.material.icons.filled.Image
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Image
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.rememberScrollState
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.ChevronRight
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Description
import androidx.compose.material.icons.filled.AudioFile
import androidx.compose.material.icons.filled.Movie
import androidx.compose.material.icons.filled.PictureAsPdf
import androidx.compose.foundation.layout.widthIn
import androidx.compose.ui.unit.Dp
import androidx.compose.material.icons.filled.Close
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import ac.mvr.phone.state.CodeStore
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.border
import ac.mvr.phone.net.CodeEntry
import ac.mvr.phone.net.CodePart
import ac.mvr.phone.net.CodeProject
import ac.mvr.phone.net.CodeSession
import ac.mvr.phone.net.CodeStatus
import ac.mvr.phone.net.DirEntry
import ac.mvr.phone.net.DirList
import ac.mvr.phone.net.ZoxideEntry
import ac.mvr.phone.net.ZoxideList
import ac.mvr.phone.net.MessageError
import ac.mvr.phone.net.PermissionAsk
import ac.mvr.phone.net.QuestionAsk
import ac.mvr.phone.net.ScreenAsk
import ac.mvr.phone.net.SessionSettings
import ac.mvr.phone.net.TokenUsage
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.ClipboardManager
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.TextRange
import androidx.compose.ui.text.input.TextFieldValue
import androidx.compose.ui.unit.DpOffset
import ac.mvr.phone.state.CodeModel
import ac.mvr.phone.state.Store
import ac.mvr.phone.state.TalkPhase
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.combinedClickable
import androidx.compose.ui.platform.LocalView
import androidx.compose.material.icons.filled.GraphicEq
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.animation.core.animateFloatAsState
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
import androidx.compose.foundation.layout.systemBarsPadding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Send
import androidx.compose.material.icons.filled.Stop
import androidx.compose.material3.ColorScheme
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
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
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.draw.rotate
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.animation.core.StartOffset
import androidx.compose.material3.TextField
import androidx.compose.material3.TextFieldDefaults
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.compose.runtime.key
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.collectLatest
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonPrimitive

private fun JsonObject.str(key: String): String? = runCatching { this[key]?.jsonPrimitive?.contentOrNull }.getOrNull()

private fun folderOf(path: String?): String = path?.trimEnd('/')?.substringAfterLast('/')?.ifEmpty { path } ?: "home"

private fun compactTokens(n: Double): String = when {
    n >= 1_000_000 -> "${(n / 1_000_000).roundToInt()}m"
    n >= 10_000 -> "${(n / 1_000).roundToInt()}k"
    else -> n.toLong().toString()
}

@Composable
private fun ContextMeter(tokens: TokenUsage?, limit: Int?) {
    if (limit == null || limit <= 0 || tokens == null) return
    val used = tokens.context
    Meter("context window", "${compactTokens(used)} / ${compactTokens(limit.toDouble())}", (used / limit).toFloat())
}

@Composable
internal fun Chip(text: String, tone: Color, onTone: Color, enabled: Boolean = true, lead: (@Composable () -> Unit)? = null, onTap: () -> Unit) {
    Row(
        modifier = Modifier
            .clip(RoundedCornerShape(999.dp))
            .background(if (enabled) tone else tone.copy(alpha = 0.4f))
            .clickable(enabled = enabled, onClick = onTap)
            .padding(start = if (lead != null) 10.dp else 14.dp, end = 14.dp, top = 8.dp, bottom = 8.dp),
        horizontalArrangement = Arrangement.spacedBy(6.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        lead?.invoke()
        Text(text, style = MaterialTheme.typography.labelLarge, color = onTone, maxLines = 1, overflow = TextOverflow.Ellipsis)
    }
}

private fun CodeModel.maker(): Maker? = makerOf(backend, providerID, modelID)

@Composable
private fun SessionDot(open: Boolean, busy: Boolean) {
    val scheme = MaterialTheme.colorScheme
    val pulse by rememberInfiniteTransition(label = "dot").animateFloat(
        initialValue = 1f,
        targetValue = 0.35f,
        animationSpec = infiniteRepeatable(tween(700), RepeatMode.Reverse),
        label = "dot",
    )
    val color = when {
        busy -> scheme.primary.copy(alpha = pulse)
        open -> Color(0xFF4EC17D)
        else -> Color.Transparent
    }
    Box(
        modifier = Modifier
            .size(8.dp)
            .clip(CircleShape)
            .background(color)
            .border(1.dp, if (busy || open) Color.Transparent else scheme.outlineVariant, CircleShape),
    )
}

@Composable
private fun SwipeToClose(enabled: Boolean, onClose: () -> Unit, content: @Composable () -> Unit) {
    if (!enabled) {
        content()
        return
    }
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
                modifier = Modifier
                    .matchParentSize()
                    .padding(start = with(density) { (width + drag).coerceAtLeast(0f).toDp() })
                    .clip(RoundedCornerShape(12.dp))
                    .background(if (armed) scheme.error else scheme.errorContainer),
                contentAlignment = Alignment.CenterEnd,
            ) {
                Row(
                    modifier = Modifier.padding(horizontal = 16.dp),
                    horizontalArrangement = Arrangement.spacedBy(6.dp),
                    verticalAlignment = Alignment.CenterVertically,
                ) {
                    Icon(Icons.Filled.Close, null, tint = tint, modifier = Modifier.size(18.dp))
                    Text(if (armed) "let go to close" else "close", style = MaterialTheme.typography.labelLarge, color = tint, maxLines = 1)
                }
            }
        }
        Box(
            modifier = Modifier
                .offset { IntOffset(drag.roundToInt(), 0) }
                .draggable(
                    orientation = Orientation.Horizontal,
                    state = rememberDraggableState { delta -> drag = (drag + delta).coerceIn(-width.toFloat(), 0f) },
                    onDragStopped = { velocity ->
                        if (-drag >= reach || (velocity < -2400f && -drag > reach / 3)) onClose()
                        animate(drag, 0f, animationSpec = spring(dampingRatio = 0.8f, stiffness = 500f)) { value, _ -> drag = value }
                    },
                ),
        ) { content() }
    }
}

@Composable
private fun SessionRow(
    session: CodeSession,
    status: CodeStatus?,
    selected: Boolean = false,
    closingUntil: Long? = null,
    onClose: (() -> Unit)? = null,
    onUndo: () -> Unit = {},
    onTap: () -> Unit,
) {
    if (closingUntil != null) {
        val stops = if (status?.type == "busy") "its turn stops" else null
        GraceRow(session.title.ifBlank { "untitled" }, "closing on the desktop", stops, closingUntil, onUndo)
        return
    }
    SwipeToClose(enabled = onClose != null, onClose = { onClose?.invoke() }) {
        SessionLine(session, status, selected, onTap)
    }
}

@Composable
private fun SessionLine(session: CodeSession, status: CodeStatus?, selected: Boolean, onTap: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val busy = status?.type == "busy"
    val waiting = status?.message == "waiting"
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(12.dp))
            .background(if (selected) scheme.surfaceContainerHigh else Color.Transparent)
            .clickable(onClick = onTap)
            .padding(horizontal = 8.dp, vertical = 8.dp),
        horizontalArrangement = Arrangement.spacedBy(10.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        SessionDot(open = session.live != null, busy = busy)
        MakerMark(makerOf(session.backend, session.providerID, session.modelID))
        Column(modifier = Modifier.weight(1f)) {
            Text(
                session.title.ifBlank { "untitled" },
                style = MaterialTheme.typography.bodyLarge,
                color = if (waiting) scheme.error else Color.Unspecified,
            )
            inBackground(session)?.let { tasks ->
                Text("$tasks in the background", style = MaterialTheme.typography.bodySmall, color = scheme.onSurfaceVariant, maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
            session.snippet?.takeIf { it.isNotBlank() }?.let { snip ->
                Text(Meaning.annotate(snip, scheme), style = MaterialTheme.typography.bodySmall, color = scheme.onSurfaceVariant, maxLines = 2, overflow = TextOverflow.Ellipsis)
            }
        }
    }
}

@Composable
fun CodeCard(store: Store, onOpen: (String) -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val sessions by store.code.sessions.collectAsStateWithLifecycle()
    val statuses by store.code.statuses.collectAsStateWithLifecycle()
    val fresh by store.code.fresh.collectAsStateWithLifecycle()
    val closing by store.code.closing.collectAsStateWithLifecycle()
    val busy = sessions.count { statuses[it.id]?.type == "busy" }
    val waiting = sessions.count { statuses[it.id]?.message == "waiting" }
    val subtitle = when {
        !fresh && sessions.isEmpty() -> "waiting for the desktop"
        waiting > 0 -> if (waiting == 1) "1 needs you" else "$waiting need you"
        busy > 0 -> "$busy working"
        else -> "idle"
    }
    val shown = sessions.filter { active(it, statuses[it.id]) }
    HomeCard(
        key = "code", store = store,
        header = { expanded, onToggle -> CardHeader("code", subtitle, expanded, onToggle) { onOpen("sessions") } },
    ) {
        if (fresh && shown.isEmpty()) Label("nothing open on the desktop")
        shown.forEach { session ->
            key(session.id) {
                val status = statuses[session.id]
                SessionRow(
                    session, status,
                    closingUntil = closing[session.id],
                    onClose = if (store.code.closable(session, status)) ({ store.code.close(session) }) else null,
                    onUndo = { store.code.undoClose(session.id) },
                ) {
                    store.code.open(session)
                    onOpen("code")
                }
            }
        }
        Row {
            Chip("new session", scheme.surfaceContainerHigh, scheme.onSurface) {
                store.code.startNew()
                onOpen("code")
            }
        }
    }
}

private val MODES = listOf("auto" to "auto", "default" to "ask", "acceptEdits" to "accept edits", "plan" to "plan")
private val EFFORTS = listOf(null, "low", "medium", "high", "xhigh", "max")

private fun chipText(model: CodeModel?, settings: SessionSettings, tunable: Boolean): String {
    val base = model?.label ?: "model"
    if (!tunable) return base
    return listOfNotNull(base, settings.effort, MODES.firstOrNull { it.first == settings.mode }?.second?.substringBefore(' ')).joinToString(" · ")
}

@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
private fun TuneSheet(
    models: List<CodeModel>,
    model: CodeModel?,
    settings: SessionSettings,
    tunable: Boolean,
    directory: String?,
    tokens: TokenUsage?,
    voice: VoicePick,
    onModel: (CodeModel) -> Unit,
    onEffort: (String?) -> Unit,
    onMode: (String) -> Unit,
    onPickDir: () -> Unit,
    onDismiss: () -> Unit,
) {
    val scheme = MaterialTheme.colorScheme
    val state = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    ModalBottomSheet(onDismissRequest = onDismiss, sheetState = state, containerColor = scheme.surfaceContainer) {
        Column(modifier = Modifier.fillMaxWidth().padding(start = 18.dp, end = 18.dp, bottom = 28.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(10.dp))
                    .background(scheme.surfaceContainerHigh)
                    .clickable(onClick = onPickDir)
                    .padding(horizontal = 12.dp, vertical = 10.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp),
            ) {
                Text(
                    directory ?: "choose a folder",
                    style = MaterialTheme.typography.bodyMedium,
                    color = scheme.onSurface,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.weight(1f),
                )
                Icon(Icons.Filled.ChevronRight, "change folder", tint = scheme.outline, modifier = Modifier.size(18.dp))
            }
            Label("model")
            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                models.forEach { option ->
                    val on = option == model
                    val ink = if (on) scheme.onPrimary else scheme.onSurface
                    Chip(
                        option.label, if (on) scheme.primary else scheme.surfaceContainerHigh, ink,
                        lead = { MakerMark(option.maker(), size = 16.dp, tint = ink.takeIf { on }) },
                    ) { onModel(option) }
                }
            }
            ContextMeter(tokens, models.firstOrNull { it == model }?.contextLimit)
            if (tunable) {
                Label("effort")
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    EFFORTS.forEach { level ->
                        val on = level == settings.effort
                        Chip(level ?: "default", if (on) scheme.primary else scheme.surfaceContainerHigh, if (on) scheme.onPrimary else scheme.onSurface) { onEffort(level) }
                    }
                }
                Label("mode")
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    MODES.forEach { (id, name) ->
                        val on = id == settings.mode
                        Chip(name, if (on) scheme.primary else scheme.surfaceContainerHigh, if (on) scheme.onPrimary else scheme.onSurface) { onMode(id) }
                    }
                }
            }
            VoiceRow(voice)
        }
    }
}

// Voice mode's voice: the phone's own engine or one the desktop speaks in.
class VoicePick(val picked: String, val offered: List<DeskVoice>?, val previewing: String?, val failed: String?, val onPick: (String) -> Unit)

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun VoiceRow(voice: VoicePick) {
    val scheme = MaterialTheme.colorScheme
    val options = listOf(DeskVoice(PHONE_VOICE, "phone")) + voice.offered.orEmpty()
    Label("voice · tap one to hear it")
    FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        options.forEach { option ->
            val on = option.id == voice.picked
            Chip(option.label, if (on) scheme.primary else scheme.surfaceContainerHigh, if (on) scheme.onPrimary else scheme.onSurface) { voice.onPick(option.id) }
        }
    }
    val playing = options.firstOrNull { it.id == voice.previewing }
    when {
        playing != null -> Text(
            if (playing.id == PHONE_VOICE) "playing the phone's voice" else "playing ${playing.label} · the first one after a while takes about ten seconds to load",
            style = MaterialTheme.typography.bodySmall,
            color = scheme.outline,
        )
        voice.failed != null -> Text("the desktop voice did not speak: ${voice.failed}", style = MaterialTheme.typography.bodySmall, color = scheme.error)
        voice.offered == null -> Label("asking the desktop for its voices")
        voice.offered.isEmpty() -> Label("the desktop voices are off")
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun DirPickerSheet(store: Store, onPick: (String) -> Unit, onDismiss: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val state = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    var query by remember { mutableStateOf("") }
    var recent by remember { mutableStateOf<ZoxideList?>(null) }
    var browse by remember { mutableStateOf<DirList?>(null) }
    var mode by remember { mutableStateOf("recent") }
    var busy by remember { mutableStateOf(false) }
    var failed by remember { mutableStateOf(false) }

    fun loadRecent() {
        busy = true; failed = false
        store.act {
            recent = store.code.zoxideDirs()
            recent?.let { if (browse == null) browse = store.code.directories(it.home.ifEmpty { "/home/m" }) }
            failed = recent == null
            busy = false
        }
    }

    fun browseTo(path: String) {
        busy = true; failed = false
        store.act {
            val listed = store.code.directories(path)
            failed = listed == null
            if (listed != null) browse = listed
            busy = false
        }
    }

    LaunchedEffect(Unit) { loadRecent() }

    val home = recent?.home ?: "/home/m"
    val recentRows = remember(recent, query, home) {
        recent?.entries.orEmpty().filter { dirMatches(tilde(it.path, home), query) }
    }
    val subdirs = remember(browse, query) {
        browse?.entries.orEmpty().filter { dirMatches(it.name, query) }
    }

    ModalBottomSheet(onDismissRequest = onDismiss, sheetState = state, containerColor = scheme.surfaceContainer) {
        Column(modifier = Modifier.fillMaxWidth().padding(start = 18.dp, end = 18.dp, bottom = 28.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                listOf("recent" to "recent", "browse" to "browse").forEach { (id, name) ->
                    val on = mode == id
                    Chip(name, if (on) scheme.primary else scheme.surfaceContainerHigh, if (on) scheme.onPrimary else scheme.onSurface) { mode = id; query = "" }
                }
            }
            OutlinedTextField(
                value = query,
                onValueChange = { query = it },
                placeholder = { Text(if (mode == "recent") "fuzzy-match your directories" else "filter this folder") },
                singleLine = true,
                shape = RoundedCornerShape(14.dp),
                textStyle = MaterialTheme.typography.bodyLarge,
                trailingIcon = {
                    if (query.isNotEmpty()) Icon(Icons.Filled.Close, "clear", tint = scheme.outline, modifier = Modifier.clickable { query = "" })
                },
                colors = OutlinedTextFieldDefaults.colors(focusedBorderColor = scheme.primary, unfocusedBorderColor = scheme.outlineVariant),
                modifier = Modifier.fillMaxWidth(),
            )
            if (mode == "recent") {
                RecentPane(busy, failed, recentRows, home, onPick)
            } else {
                BrowsePane(busy, failed, browse, home, subdirs, onPick, ::browseTo)
            }
        }
    }
}

@Composable
private fun RecentPane(busy: Boolean, failed: Boolean, rows: List<ZoxideEntry>, home: String, onPick: (String) -> Unit) {
    val scheme = MaterialTheme.colorScheme
    Label(if (busy) "reading the directories…" else "${rows.size} known · tap to open there", color = scheme.onSurfaceVariant)
    if (failed) Label("the desktop did not answer", color = scheme.error)
    LazyColumn(modifier = Modifier.heightIn(max = 320.dp), verticalArrangement = Arrangement.spacedBy(2.dp)) {
        items(rows, key = { it.path }) { entry ->
            DirRow(tilde(entry.path, home), entry.score.takeIf { it > 0 }?.let { "%.0f".format(it) }, scheme) { onPick(entry.path) }
        }
    }
}

@Composable
private fun BrowsePane(busy: Boolean, failed: Boolean, browse: DirList?, home: String, subdirs: List<DirEntry>, onPick: (String) -> Unit, onBrowseTo: (String) -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val currentPath = browse?.path
    Label(if (busy) "reading…" else "in ${tilde(currentPath ?: "…", home)}", color = scheme.onSurfaceVariant)
    if (failed) Label("the desktop did not answer", color = scheme.error)
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        if (currentPath != null) Chip("use this folder", scheme.primary, scheme.onPrimary) { onPick(currentPath) }
        browse?.parent?.let { Chip("..", scheme.surfaceContainerHigh, scheme.onSurface) { onBrowseTo(it) } }
    }
    LazyColumn(modifier = Modifier.heightIn(max = 320.dp), verticalArrangement = Arrangement.spacedBy(2.dp)) {
        items(subdirs, key = { it.name }) { entry ->
            val child = (if (currentPath == "/" || currentPath == null) "" else currentPath) + "/" + entry.name
            DirRow(entry.name, null, scheme) { onBrowseTo(child) }
        }
    }
}

@Composable
private fun DirRow(name: String, tail: String?, scheme: ColorScheme, onTap: () -> Unit) {
    Row(
        modifier = Modifier.fillMaxWidth().clickable(onClick = onTap).padding(horizontal = 8.dp, vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Text(name, style = MaterialTheme.typography.bodyLarge, color = scheme.onSurface, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
        if (tail != null) Text(tail, style = MaterialTheme.typography.labelMedium, color = scheme.outline)
        Icon(Icons.Filled.ChevronRight, null, tint = scheme.outline, modifier = Modifier.size(16.dp))
    }
}

@Composable
private fun SessionHeader(
    current: CodeSession?,
    chip: String,
    maker: Maker?,
    reachable: Boolean,
    onCollapse: () -> Unit,
    onRename: (String) -> Unit,
    onPick: () -> Unit,
    onModel: () -> Unit,
    talking: Boolean,
    onTalk: () -> Unit,
    onVoice: () -> Unit,
) {
    val scheme = MaterialTheme.colorScheme
    var editing by remember(current?.id) { mutableStateOf(false) }
    if (editing && current != null) {
        TitleEditor(current.title, onSave = { editing = false; onRename(it) }, onCancel = { editing = false })
        return
    }
    Row(modifier = Modifier.fillMaxWidth().padding(horizontal = 4.dp, vertical = 2.dp), verticalAlignment = Alignment.CenterVertically) {
        IconButton(onClick = onCollapse) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "home", tint = scheme.onSurface) }
        Column(modifier = Modifier.weight(1f), horizontalAlignment = Alignment.CenterHorizontally) {
            Text(
                current?.title?.ifBlank { null } ?: if (current == null) "new session" else "untitled",
                style = MaterialTheme.typography.titleMedium,
                color = scheme.onSurface,
                textAlign = TextAlign.Center,
                modifier = Modifier.clip(RoundedCornerShape(8.dp)).clickable { if (current != null) editing = true else onPick() }.padding(horizontal = 8.dp),
            )
            Row(
                modifier = Modifier.clip(RoundedCornerShape(8.dp)).clickable(onClick = onModel).padding(horizontal = 8.dp, vertical = 1.dp),
                horizontalArrangement = Arrangement.spacedBy(5.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                if (maker != null) MakerMark(maker, size = 13.dp)
                Text(chip, style = MaterialTheme.typography.bodyMedium, color = scheme.onSurfaceVariant, maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
        }
        Box(modifier = Modifier.size(width = 20.dp, height = 48.dp), contentAlignment = Alignment.Center) { Reachability(reachable) }
        TalkButton(talking, onTalk = { if (talking || reachable) onTalk() }, onVoice = onVoice) {
            Icon(
                Icons.Filled.GraphicEq,
                if (talking) "end voice mode" else "voice mode",
                tint = when {
                    talking -> scheme.onPrimaryContainer
                    reachable -> scheme.onSurface
                    else -> scheme.outline
                },
            )
        }
    }
}

// Tap starts or ends voice mode; holding it opens the voice picker, which
// needs no desktop, so the hold works while the desktop is away.
@OptIn(ExperimentalFoundationApi::class)
@Composable
private fun TalkButton(talking: Boolean, onTalk: () -> Unit, onVoice: () -> Unit, icon: @Composable () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val haptic = LocalHapticFeedback.current
    Box(
        modifier = Modifier
            .size(48.dp)
            .clip(CircleShape)
            .combinedClickable(
                onClick = onTalk,
                onLongClickLabel = "choose the voice",
                onLongClick = {
                    haptic.performHapticFeedback(HapticFeedbackType.LongPress)
                    onVoice()
                },
            ),
        contentAlignment = Alignment.Center,
    ) {
        Box(
            modifier = Modifier.size(38.dp).clip(CircleShape).background(if (talking) scheme.primaryContainer else Color.Transparent),
            contentAlignment = Alignment.Center,
        ) { icon() }
    }
}

@Composable
private fun Chevron(open: Boolean, tint: Color) {
    Icon(Icons.Filled.ChevronRight, null, tint = tint.copy(alpha = 0.7f), modifier = Modifier.size(18.dp).rotate(if (open) 90f else 0f))
}

@Composable
private fun WorkingLine(tint: Color) {
    val pulse = rememberInfiniteTransition(label = "working")
    Row(modifier = Modifier.padding(vertical = 4.dp), horizontalArrangement = Arrangement.spacedBy(10.dp), verticalAlignment = Alignment.CenterVertically) {
        Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
            repeat(3) { index ->
                val alpha by pulse.animateFloat(
                    initialValue = 0.2f,
                    targetValue = 1f,
                    animationSpec = infiniteRepeatable(tween(600), RepeatMode.Reverse, StartOffset(index * 200)),
                    label = "dot$index",
                )
                Box(modifier = Modifier.size(6.dp).clip(CircleShape).background(tint.copy(alpha = alpha)))
            }
        }
        Text("working…", style = ReplyBody, color = tint)
    }
}

@Composable
private fun BackgroundLine(tasks: String?) {
    if (tasks == null) return
    val tint = MaterialTheme.colorScheme.onSurfaceVariant
    Row(
        modifier = Modifier.fillMaxWidth().padding(horizontal = 14.dp, vertical = 2.dp),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        CircularProgressIndicator(color = tint, strokeWidth = 1.5.dp, modifier = Modifier.size(12.dp))
        Text("$tasks running in the background", style = MaterialTheme.typography.labelMedium, color = tint, maxLines = 1, overflow = TextOverflow.Ellipsis)
    }
}

@Composable
private fun RoundButton(icon: ImageVector, label: String, tint: Color, enabled: Boolean = true, onClick: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    Box(
        modifier = Modifier
            .padding(vertical = 6.dp)
            .size(44.dp)
            .clip(CircleShape)
            .background(scheme.onSurface.copy(alpha = if (enabled) 0.09f else 0.04f))
            .clickable(enabled = enabled, onClick = onClick),
        contentAlignment = Alignment.Center,
    ) {
        Icon(icon, label, tint = if (enabled) tint else tint.copy(alpha = 0.4f), modifier = Modifier.size(22.dp))
    }
}

@Composable
private fun TitleEditor(title: String, onSave: (String) -> Unit, onCancel: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    var field by remember { mutableStateOf(TextFieldValue(title, TextRange(title.length))) }
    val focus = remember { FocusRequester() }
    LaunchedEffect(Unit) { runCatching { focus.requestFocus() } }
    BackHandler(onBack = onCancel)
    Row(
        modifier = Modifier.fillMaxWidth().padding(start = 14.dp, end = 4.dp, top = 4.dp, bottom = 4.dp),
        horizontalArrangement = Arrangement.spacedBy(2.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        OutlinedTextField(
            value = field,
            onValueChange = { field = it.copy(text = it.text.replace('\n', ' ')) },
            textStyle = MaterialTheme.typography.titleMedium,
            placeholder = { Text("name this session") },
            maxLines = 4,
            shape = RoundedCornerShape(14.dp),
            keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Sentences, imeAction = ImeAction.Done),
            keyboardActions = KeyboardActions(onDone = { onSave(field.text) }),
            colors = OutlinedTextFieldDefaults.colors(focusedBorderColor = scheme.primary, unfocusedBorderColor = scheme.outlineVariant),
            modifier = Modifier.weight(1f).focusRequester(focus),
        )
        IconButton(onClick = { onSave(field.text) }) { Icon(Icons.Filled.Check, "rename", tint = scheme.primary) }
        IconButton(onClick = onCancel) { Icon(Icons.Filled.Close, "cancel", tint = scheme.onSurfaceVariant) }
    }
}

@Composable
private fun ToolLine(part: CodePart) {
    val scheme = MaterialTheme.colorScheme
    var open by remember(part.id) { mutableStateOf(false) }
    val state = part.state
    val status = state?.status ?: "pending"
    val input = state?.input
    val title = state?.title ?: input?.str("command") ?: input?.str("filePath") ?: input?.str("pattern") ?: input?.str("description") ?: ""
    val tint = when (status) {
        "error" -> scheme.error
        "completed" -> scheme.onSurfaceVariant
        else -> scheme.primary
    }
    Column(
        modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(10.dp)).clickable { open = !open }.padding(horizontal = 2.dp, vertical = 3.dp),
        verticalArrangement = Arrangement.spacedBy(4.dp),
    ) {
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalAlignment = Alignment.CenterVertically) {
            Text(part.tool ?: "tool", style = Trail, fontWeight = FontWeight.Medium, color = tint)
            Text(
                title,
                style = Trail,
                color = scheme.onSurfaceVariant.copy(alpha = 0.75f),
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
                modifier = Modifier.weight(1f, fill = false),
            )
            Chevron(open, tint)
        }
        if (open) {
            val body = state?.error ?: state?.output ?: input?.toString() ?: ""
            Text(body.take(4000), style = MaterialTheme.typography.labelMedium, color = scheme.onSurfaceVariant)
        }
    }
}

@Composable
private fun ReasoningLine(part: CodePart) {
    val scheme = MaterialTheme.colorScheme
    var open by remember(part.id) { mutableStateOf(false) }
    val text = part.text ?: return
    if (text.isBlank()) return
    Column(
        modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(10.dp)).clickable { open = !open }.padding(horizontal = 2.dp, vertical = 3.dp),
        verticalArrangement = Arrangement.spacedBy(4.dp),
    ) {
        Row(horizontalArrangement = Arrangement.spacedBy(6.dp), verticalAlignment = Alignment.CenterVertically) {
            Text(if (open) "thinking" else "thinking · ${text.lines().size} lines", style = Trail, color = scheme.onSurfaceVariant)
            Chevron(open, scheme.onSurfaceVariant)
        }
        if (open) Text(text, style = MaterialTheme.typography.bodyMedium, color = scheme.onSurface.copy(alpha = 0.7f))
    }
}

@Composable
private fun StoppedLine(chip: String?, onResend: (String) -> Unit) {
    val scheme = MaterialTheme.colorScheme
    Row(horizontalArrangement = Arrangement.spacedBy(10.dp), verticalAlignment = Alignment.CenterVertically) {
        Label("stopped", color = scheme.error)
        if (chip != null) Chip("resend", scheme.surfaceContainerHigh, scheme.onSurface) { onResend(chip) }
    }
}

@Composable
private fun UserEntry(entry: CodeEntry, stops: Stops, onEdit: (String, String) -> Unit, onResend: (String) -> Unit) {
    val clipboard = LocalClipboardManager.current
    val text = said(entry)
    if (text.isBlank()) return
    val chip = stops.chips[entry.info.id]
    val resend = { onResend(text) }.takeIf { stops.resend.containsKey(entry.info.id) }
    val actions = saidActions(Said.TAKEN, text, clipboard, onEdit = { onEdit(entry.info.id, text) }, onResend = resend)
    Column(modifier = Modifier.fillMaxWidth(), horizontalAlignment = Alignment.End, verticalArrangement = Arrangement.spacedBy(6.dp)) {
        UserBubble(text, faded = false, actions = actions)
        if (chip != null) StoppedLine(chip, onResend)
    }
}

private fun saidActions(
    said: Said,
    text: String,
    clipboard: ClipboardManager,
    onEdit: () -> Unit,
    onResend: (() -> Unit)? = null,
): List<Pair<String, () -> Unit>> = heldActions(said, resendable = onResend != null).map { label ->
    label to when (label) {
        "copy" -> { { clipboard.setText(AnnotatedString(CodeStore.split(text).first.ifEmpty { text })) } }
        "edit" -> onEdit
        else -> onResend ?: {}
    }
}

@Composable
private fun TurnError(error: MessageError, chip: String?, onResend: (String) -> Unit, onRetry: (() -> Unit)?) {
    if (error.name == ABORTED) {
        StoppedLine(chip, onResend)
        return
    }
    val scheme = MaterialTheme.colorScheme
    val clipboard = LocalClipboardManager.current
    Row(horizontalArrangement = Arrangement.spacedBy(10.dp), verticalAlignment = Alignment.CenterVertically) {
        Box(modifier = Modifier.weight(1f, fill = false)) {
            Held(listOf("copy" to { clipboard.setText(AnnotatedString(error.text)) })) { Label(error.text, color = scheme.error) }
        }
        if (onRetry != null) Chip("retry", scheme.surfaceContainerHigh, scheme.onSurface) { onRetry() }
    }
}

@Composable
private fun EditingLine(onCancel: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    Row(
        modifier = Modifier.fillMaxWidth().padding(start = 20.dp, end = 14.dp, top = 6.dp),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Label("editing · rewinds to here", modifier = Modifier.weight(1f), color = scheme.primary)
        Chip("cancel", scheme.surfaceContainerHigh, scheme.onSurface) { onCancel() }
    }
}

@Composable
private fun Held(actions: List<Pair<String, () -> Unit>>, onTap: (() -> Unit)? = null, content: @Composable () -> Unit) {
    var at by remember { mutableStateOf<Offset?>(null) }
    var height by remember { mutableIntStateOf(0) }
    val haptic = LocalHapticFeedback.current
    val density = LocalDensity.current
    Box(
        modifier = Modifier
            .onSizeChanged { height = it.height }
            .pointerInput(Unit) {
                detectTapGestures(
                    onTap = onTap?.let { tap -> { _: Offset -> tap() } },
                    onLongPress = { point ->
                        haptic.performHapticFeedback(HapticFeedbackType.LongPress)
                        at = point
                    },
                )
            },
    ) {
        content()
        val point = at ?: Offset.Zero
        DropdownMenu(
            expanded = at != null,
            onDismissRequest = { at = null },
            offset = with(density) { DpOffset(point.x.toDp(), (point.y - height).toDp()) },
        ) {
            actions.forEach { (label, act) ->
                DropdownMenuItem(text = { Text(label) }, onClick = { at = null; act() })
            }
        }
    }
}

@Composable
private fun CallsView(calls: ShownCalls) {
    if (!calls.squashed) {
        Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
            calls.parts.forEach { if (it.type == "tool") ToolLine(it) else ReasoningLine(it) }
        }
        return
    }
    val scheme = MaterialTheme.colorScheme
    var open by remember(calls.key) { mutableStateOf(false) }
    val tools = calls.parts.filter { it.type == "tool" }
    val live = tools.last().takeIf { it.state?.status != "completed" && it.state?.status != "error" }
    val failed = tools.count { it.state?.status == "error" }
    val names = tools.groupingBy { it.tool ?: "tool" }.eachCount().entries
        .sortedByDescending { it.value }
        .joinToString(" · ") { (name, count) -> if (count > 1) "$name ×$count" else name }
    val tint = when {
        live != null -> scheme.primary
        failed > 0 -> scheme.error
        else -> scheme.onSurfaceVariant
    }
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Row(
            modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(10.dp)).clickable { open = !open }.padding(horizontal = 2.dp, vertical = 3.dp),
            horizontalArrangement = Arrangement.spacedBy(6.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text("${tools.size} calls", style = Trail, fontWeight = FontWeight.Medium, color = tint)
            Text(
                listOfNotNull(names, "$failed failed".takeIf { failed > 0 }).joinToString(" · "),
                style = Trail,
                color = scheme.onSurfaceVariant.copy(alpha = 0.75f),
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
                modifier = Modifier.weight(1f, fill = false),
            )
            Chevron(open, tint)
        }
        if (open) {
            Column(modifier = Modifier.padding(start = 14.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                calls.parts.forEach { if (it.type == "tool") ToolLine(it) else ReasoningLine(it) }
            }
        } else if (live != null) {
            Box(modifier = Modifier.padding(start = 14.dp)) { ToolLine(live) }
        }
    }
}

@Composable
private fun EntryView(
    entry: CodeEntry,
    scheme: ColorScheme,
    stops: Stops,
    onEdit: (String, String) -> Unit,
    onResend: (String) -> Unit,
    onRetry: (() -> Unit)?,
    parts: List<CodePart> = entry.parts,
    tail: Boolean = true,
    onRedo: (String) -> Unit = {},
    opening: Map<String, Int> = emptyMap(),
    onOpenFile: (String) -> Unit = {},
) {
    val clipboard = LocalClipboardManager.current
    val chip = stops.chips[entry.info.id]
    if (entry.info.role == "user") {
        UserEntry(entry, stops, onEdit, onResend)
        return
    }
    val words = entry.parts.filter { it.type == "text" && !it.ignored }.mapNotNull { it.text }.filter { it.isNotBlank() }.joinToString("\n\n")
    val copy = listOfNotNull<Pair<String, () -> Unit>>(
        "copy" to { clipboard.setText(AnnotatedString(Meaning.unmark(words))) },
        onRetry?.let { "retry" to it },
    )
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        parts.forEach { part ->
            when (part.type) {
                "text" -> {
                    val text = part.text
                    if (!part.ignored && !text.isNullOrBlank()) Held(copy) { MarkdownText(text, scheme) }
                }
                "reasoning" -> ReasoningLine(part)
                "tool" -> ToolPart(part, onRedo, opening, onOpenFile)
                "divider" -> Row(modifier = Modifier.fillMaxWidth().padding(vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                    Box(modifier = Modifier.weight(1f).height(1.dp).background(scheme.outlineVariant))
                    Label(part.text.orEmpty(), modifier = Modifier.padding(horizontal = 10.dp), color = scheme.outline)
                    Box(modifier = Modifier.weight(1f).height(1.dp).background(scheme.outlineVariant))
                }
            }
        }
        entry.info.error?.takeIf { tail }?.let { error -> TurnError(error, chip, onResend, onRetry) }
    }
}

@Composable
private fun UserBubble(text: String, faded: Boolean, actions: List<Pair<String, () -> Unit>> = emptyList()) {
    Column(modifier = Modifier.fillMaxWidth().padding(start = 40.dp).alpha(if (faded) 0.6f else 1f), horizontalAlignment = Alignment.End) {
        if (actions.isEmpty()) BubbleBody(text) else Held(actions) { BubbleBody(text) }
    }
}

@Composable
private fun BubbleBody(text: String) {
    val scheme = MaterialTheme.colorScheme
    val (words, attached) = CodeStore.split(text)
    val pictures = attached.filter { it.picture }
    Column(
        horizontalAlignment = Alignment.End,
        verticalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        attached.filterNot { it.picture }.forEach { file -> FileChip(file.name) }
        if (pictures.isNotEmpty()) {
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                pictures.forEach { picture ->
                    val thumb = CodeStore.sentThumbs[picture.path]
                    if (thumb != null) {
                        Image(thumb.asImageBitmap(), "picture", contentScale = ContentScale.Crop, modifier = Modifier.size(96.dp).clip(RoundedCornerShape(14.dp)))
                    } else {
                        Row(
                            modifier = Modifier.clip(RoundedCornerShape(14.dp)).background(scheme.surfaceContainerHigh).padding(horizontal = 12.dp, vertical = 10.dp),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(6.dp),
                        ) {
                            Icon(Icons.Filled.Image, null, tint = scheme.onSurfaceVariant, modifier = Modifier.size(18.dp))
                            Text("picture", style = MaterialTheme.typography.bodyMedium, color = scheme.onSurfaceVariant)
                        }
                    }
                }
            }
        }
        if (words.isNotEmpty()) {
            Box(modifier = Modifier.clip(RoundedCornerShape(20.dp)).background(scheme.surfaceContainerHigh).padding(horizontal = 16.dp, vertical = 10.dp)) {
                Text(words, style = ReplyBody, color = scheme.onSurface)
            }
        }
    }
}

// A file the session sent: one tap fetches it from the desktop and shows it in the viewer.
@Composable
private fun ToolPart(part: CodePart, onRedo: (String) -> Unit, opening: Map<String, Int>, onOpenFile: (String) -> Unit) {
    val answered = answeredOf(part)
    when {
        answered != null -> AnsweredCard(answered, part.id, onRedo)
        isSentFiles(part) && sentFiles(part).isNotEmpty() -> SentFilesCard(part, opening, onOpenFile)
        else -> ToolLine(part)
    }
}

@Composable
private fun SentFilesCard(part: CodePart, opening: Map<String, Int>, onOpen: (String) -> Unit) {
    val scheme = MaterialTheme.colorScheme
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        sentCaption(part)?.let { Text(it, style = Trail, color = scheme.onSurfaceVariant) }
        sentFiles(part).forEach { path ->
            val name = fileName(path)
            val busy = path in opening
            Row(
                modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(14.dp)).background(scheme.surfaceContainerHigh)
                    .clickable(enabled = !busy, onClickLabel = "open") { onOpen(path) }
                    .padding(horizontal = 12.dp, vertical = 10.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                Icon(fileIcon(name), null, tint = scheme.onSurfaceVariant, modifier = Modifier.size(20.dp))
                Column(modifier = Modifier.weight(1f)) {
                    Text(name, style = MaterialTheme.typography.bodyMedium, color = scheme.onSurface, maxLines = 2, overflow = TextOverflow.Ellipsis)
                    val folder = fileFolder(path)
                    if (folder.isNotEmpty()) Text(folder, style = Trail, color = scheme.onSurfaceVariant, maxLines = 1, overflow = TextOverflow.Ellipsis)
                }
                if (busy) CircularProgressIndicator(strokeWidth = 2.dp, color = scheme.primary, modifier = Modifier.size(18.dp))
            }
        }
    }
}

internal fun fileIcon(name: String): androidx.compose.ui.graphics.vector.ImageVector {
    val ext = name.substringAfterLast('.', "").lowercase()
    val mime = android.webkit.MimeTypeMap.getSingleton().getMimeTypeFromExtension(ext).orEmpty()
    return when {
        ext == "pdf" -> Icons.Filled.PictureAsPdf
        mime.startsWith("image/") -> Icons.Filled.Image
        mime.startsWith("audio/") -> Icons.Filled.AudioFile
        mime.startsWith("video/") -> Icons.Filled.Movie
        else -> Icons.Filled.Description
    }
}

@Composable
private fun FileChip(name: String, modifier: Modifier = Modifier, end: Dp = 12.dp) {
    val scheme = MaterialTheme.colorScheme
    Row(
        modifier = modifier.clip(RoundedCornerShape(14.dp)).background(scheme.surfaceContainerHigh).padding(start = 12.dp, end = end, top = 10.dp, bottom = 10.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        Icon(if (name.endsWith(".pdf", ignoreCase = true)) Icons.Filled.PictureAsPdf else Icons.Filled.Description, null, tint = scheme.onSurfaceVariant, modifier = Modifier.size(18.dp))
        Text(name, style = MaterialTheme.typography.bodyMedium, color = scheme.onSurfaceVariant, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.widthIn(max = 220.dp))
    }
}

@Composable
private fun PendingBubble(text: String, queued: Boolean, onUnqueue: () -> Unit) {
    if (queued) {
        QueuedLine(text, onUnqueue)
        return
    }
    val scheme = MaterialTheme.colorScheme
    val clipboard = LocalClipboardManager.current
    Column(modifier = Modifier.fillMaxWidth(), horizontalAlignment = Alignment.End, verticalArrangement = Arrangement.spacedBy(4.dp)) {
        UserBubble(text, faded = true, actions = saidActions(Said.SENT, text, clipboard, onEdit = {}))
        Label("sent · waiting for the session", color = scheme.tertiary)
    }
}

@Composable
private fun QueuedLine(text: String, onUnqueue: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val (words, attached) = CodeStore.split(text)
    val gist = words.ifBlank { attached.joinToString(", ") { it.name } }.replace(Regex("\\s+"), " ").trim()
    val clipboard = LocalClipboardManager.current
    Held(saidActions(Said.QUEUED, text, clipboard, onEdit = onUnqueue), onTap = onUnqueue) {
        Row(
            modifier = Modifier.fillMaxWidth().padding(start = 40.dp),
            horizontalArrangement = Arrangement.spacedBy(8.dp, Alignment.End),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Label("queued", color = scheme.tertiary)
            Text(
                gist,
                style = MaterialTheme.typography.bodySmall,
                color = scheme.onSurfaceVariant,
                maxLines = 2,
                overflow = TextOverflow.Ellipsis,
                modifier = Modifier.weight(1f, fill = false),
            )
        }
    }
}

@Composable
private fun PermissionCard(ask: PermissionAsk, onReply: (String) -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val plan = ask.metadata?.str("plan")
    val lines = ask.metadata?.str("command")?.let { listOf(it) } ?: if (plan != null) emptyList() else ask.patterns.take(3)
    Column(
        modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(16.dp)).background(scheme.surfaceContainerHigh).padding(14.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        Text(if (plan != null) "has a plan ready" else "wants to ${ask.permission}", style = MaterialTheme.typography.titleMedium, color = scheme.tertiary)
        plan?.let { MarkdownText(it, scheme) }
        lines.forEach { Text(it, style = MaterialTheme.typography.labelMedium, color = scheme.onSurfaceVariant, maxLines = 3, overflow = TextOverflow.Ellipsis) }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Chip("once", scheme.primary, scheme.onPrimary) { onReply("once") }
            Chip("always", scheme.surfaceContainer, scheme.onSurface) { onReply("always") }
            Chip("reject", scheme.error, scheme.onError) { onReply("reject") }
        }
    }
}

private fun boxHint(dictating: DictationPhase): String = when (dictating) {
    DictationPhase.IDLE -> "say what to do"
    DictationPhase.HEARING -> "transcribing… you can type"
    DictationPhase.KEPT -> "not transcribed · ↻ retries"
}

@Composable
private fun AttachButton(enabled: Boolean, onPicture: () -> Unit, onFile: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    var choosing by remember { mutableStateOf(false) }
    Box {
        RoundButton(Icons.Filled.Add, "attach", scheme.onSurface, enabled = enabled) { choosing = true }
        DropdownMenu(expanded = choosing, onDismissRequest = { choosing = false }) {
            DropdownMenuItem(
                text = { Text("a picture") },
                leadingIcon = { Icon(Icons.Filled.Image, null) },
                onClick = { choosing = false; onPicture() },
            )
            DropdownMenuItem(
                text = { Text("a file or pdf") },
                leadingIcon = { Icon(Icons.Filled.Description, null) },
                onClick = { choosing = false; onFile() },
            )
        }
    }
}

@Composable
private fun AttachmentRow(attachments: List<CodeStore.Attachment>, uploading: Boolean, onDetach: (String) -> Unit, onStop: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    Row(
        modifier = Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()).padding(start = 14.dp, end = 14.dp, top = 6.dp),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        attachments.forEach { file ->
            Box {
                val thumb = file.thumb
                if (!file.picture) {
                    FileChip(file.name, Modifier.height(64.dp), end = 30.dp)
                } else if (thumb != null) {
                    Image(thumb.asImageBitmap(), null, contentScale = ContentScale.Crop, modifier = Modifier.size(64.dp).clip(RoundedCornerShape(12.dp)))
                } else {
                    Box(modifier = Modifier.size(64.dp).clip(RoundedCornerShape(12.dp)).background(scheme.surfaceContainerHigh), contentAlignment = Alignment.Center) {
                        Icon(Icons.Filled.Image, "picture", tint = scheme.onSurfaceVariant)
                    }
                }
                CornerClose("remove", Modifier.align(Alignment.TopEnd)) { onDetach(file.path) }
            }
        }
        if (uploading) Box(modifier = Modifier.size(64.dp).clip(RoundedCornerShape(12.dp)).background(scheme.surfaceContainerHigh), contentAlignment = Alignment.Center) {
            CircularProgressIndicator(strokeWidth = 2.dp, modifier = Modifier.size(20.dp))
            CornerClose("stop the upload", Modifier.align(Alignment.TopEnd), onStop)
        }
    }
}

@Composable
private fun CornerClose(label: String, modifier: Modifier, onTap: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    Box(
        modifier = modifier.padding(3.dp).size(22.dp).clip(CircleShape).background(scheme.surface.copy(alpha = 0.8f)).clickable(onClick = onTap),
        contentAlignment = Alignment.Center,
    ) {
        Icon(Icons.Filled.Close, label, tint = scheme.onSurface, modifier = Modifier.size(14.dp))
    }
}

// Takes no words only while the microphone of the box itself is on, which ✕ and ✓ end.
@Composable
private fun MessageField(field: TextFieldValue, listening: String?, hint: String, modifier: Modifier, onChange: (TextFieldValue) -> Unit) {
    TextField(
        value = field,
        onValueChange = onChange,
        modifier = modifier,
        enabled = listening == null,
        placeholder = { Text(listening ?: hint, color = if (listening != null) MaterialTheme.colorScheme.error else Color.Unspecified) },
        maxLines = 6,
        textStyle = MaterialTheme.typography.bodyLarge,
        colors = TextFieldDefaults.colors(
            focusedContainerColor = Color.Transparent,
            unfocusedContainerColor = Color.Transparent,
            disabledContainerColor = Color.Transparent,
            focusedIndicatorColor = Color.Transparent,
            unfocusedIndicatorColor = Color.Transparent,
            disabledIndicatorColor = Color.Transparent,
        ),
    )
}

@Composable
private fun Composer(
    field: TextFieldValue,
    focus: FocusRequester,
    busy: Boolean,
    reachable: Boolean,
    attached: Boolean,
    uploading: Boolean,
    onChange: (TextFieldValue) -> Unit,
    onSend: () -> Unit,
    onStop: () -> Unit,
    onPicture: () -> Unit,
    onFile: () -> Unit,
    dictating: DictationPhase,
    talking: Boolean,
    onSpoken: (File?) -> Unit,
    onDrop: () -> Unit,
    onRetry: () -> Unit,
) {
    val scheme = MaterialTheme.colorScheme
    val context = LocalContext.current
    val voice = remember { Voice(context) }
    var recording by remember { mutableStateOf(false) }
    var since by remember { mutableLongStateOf(0L) }
    var seconds by remember { mutableIntStateOf(0) }
    DisposableEffect(Unit) { onDispose { voice.cancel() } }
    LaunchedEffect(recording) {
        while (recording) {
            seconds = ((System.currentTimeMillis() - since) / 1000).toInt()
            delay(250)
        }
    }
    fun listen() {
        if (voice.start()) {
            since = System.currentTimeMillis()
            seconds = 0
            recording = true
        } else {
            onSpoken(null)
        }
    }
    val askMic = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted -> if (granted) listen() }
    val empty = field.text.isBlank() && !attached && !uploading
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(start = 10.dp, end = 10.dp, top = 6.dp, bottom = 10.dp)
            .clip(RoundedCornerShape(28.dp))
            .background(scheme.surfaceContainerHigh)
            .padding(horizontal = 6.dp),
        verticalAlignment = Alignment.Bottom,
    ) {
        if (recording) {
            RoundButton(Icons.Filled.Close, "drop the recording", scheme.error) { voice.cancel(); recording = false }
        } else if (dictating != DictationPhase.IDLE) {
            RoundButton(Icons.Filled.Close, "drop what was said", scheme.error, onClick = onDrop)
        } else {
            AttachButton(reachable && !uploading, onPicture, onFile)
        }
        val listening = if (recording) "listening · %d:%02d · ✓ sends it".format(seconds / 60, seconds % 60) else null
        MessageField(field, listening, boxHint(dictating), Modifier.weight(1f).focusRequester(focus), onChange)
        when (boxButton(recording, empty, dictating, talking, busy)) {
            BoxButton.DONE -> RoundButton(Icons.Filled.Check, "send what was said", scheme.primary) { recording = false; onSpoken(voice.finish()) }
            BoxButton.WAIT -> Box(modifier = Modifier.padding(vertical = 6.dp).size(44.dp), contentAlignment = Alignment.Center) {
                CircularProgressIndicator(strokeWidth = 2.dp, modifier = Modifier.size(20.dp))
            }
            BoxButton.RETRY -> RoundButton(Icons.Filled.Refresh, "try again", scheme.primary, onClick = onRetry)
            BoxButton.NONE -> Unit
            BoxButton.MIC -> RoundButton(Icons.Filled.Mic, "speak a prompt", scheme.onSurface, enabled = reachable) {
                if (ContextCompat.checkSelfPermission(context, Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) listen()
                else askMic.launch(Manifest.permission.RECORD_AUDIO)
            }
            // The sessions answer on their own port: they can be up while [reachable],
            // which is the phone bridge, says otherwise. A send that fails puts the words back.
            BoxButton.STOP -> RoundButton(Icons.Filled.Stop, "stop", scheme.error, onClick = onStop)
            BoxButton.SEND -> RoundButton(Icons.AutoMirrored.Filled.Send, "send", scheme.primary, enabled = !uploading, onClick = onSend)
        }
    }
}

private fun talkStatus(phase: TalkPhase): String = when (phase) {
    TalkPhase.LISTENING -> "listening · pause to send"
    TalkPhase.ASKING -> "answer out loud"
    TalkPhase.HEARING -> "transcribing…"
    TalkPhase.WORKING -> "claude is working…"
    TalkPhase.SPEAKING -> "speaking · talk or tap to cut in"
}

@Composable
private fun TalkMark(phase: TalkPhase, level: Float) {
    val scheme = MaterialTheme.colorScheme
    val grown by animateFloatAsState(level, label = "level")
    Box(modifier = Modifier.size(22.dp), contentAlignment = Alignment.Center) {
        when (phase) {
            TalkPhase.LISTENING, TalkPhase.ASKING -> Box(modifier = Modifier.size(8.dp + 14.dp * grown).clip(CircleShape).background(scheme.primary))
            TalkPhase.HEARING, TalkPhase.WORKING -> CircularProgressIndicator(strokeWidth = 2.dp, modifier = Modifier.size(16.dp))
            TalkPhase.SPEAKING -> Icon(Icons.Filled.GraphicEq, null, tint = scheme.primary, modifier = Modifier.size(20.dp))
        }
    }
}

@Composable
private fun TalkPanel(phase: TalkPhase, level: Float, heard: String, onEnd: () -> Unit, onAct: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(start = 10.dp, end = 10.dp, top = 6.dp, bottom = 10.dp)
            .clip(RoundedCornerShape(28.dp))
            .background(scheme.surfaceContainerHigh)
            .padding(horizontal = 6.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        RoundButton(Icons.Filled.Close, "end voice mode", scheme.onSurface, onClick = onEnd)
        // While it speaks the whole bar is a target: a tap anywhere cuts the voice.
        val cutIn = if (phase == TalkPhase.SPEAKING) Modifier.clickable(onClickLabel = "interrupt and talk", onClick = onAct) else Modifier
        Column(modifier = Modifier.weight(1f).then(cutIn).padding(horizontal = 10.dp, vertical = 8.dp), verticalArrangement = Arrangement.spacedBy(2.dp)) {
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                TalkMark(phase, level)
                Text(talkStatus(phase), style = MaterialTheme.typography.bodyLarge, color = scheme.onSurface, maxLines = 1, overflow = TextOverflow.Ellipsis)
            }
            if (heard.isNotBlank()) Text(heard, style = MaterialTheme.typography.labelMedium, color = scheme.onSurfaceVariant, maxLines = 2, overflow = TextOverflow.Ellipsis)
        }
        when (phase) {
            TalkPhase.LISTENING, TalkPhase.ASKING -> RoundButton(Icons.Filled.Check, "send what was said", scheme.primary, onClick = onAct)
            TalkPhase.SPEAKING -> RoundButton(Icons.Filled.Mic, "interrupt and talk", scheme.primary, onClick = onAct)
            TalkPhase.WORKING -> RoundButton(Icons.Filled.Stop, "stop", scheme.error, onClick = onAct)
            TalkPhase.HEARING -> Box(modifier = Modifier.padding(vertical = 6.dp).size(44.dp))
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun SessionSheet(
    sessions: List<CodeSession>,
    projects: List<CodeProject>,
    statuses: Map<String, CodeStatus>,
    currentId: String?,
    closing: Map<String, Long>,
    closable: (CodeSession, CodeStatus?) -> Boolean,
    onClose: (CodeSession) -> Unit,
    onUndo: (String) -> Unit,
    onPick: (CodeSession) -> Unit,
    onNew: (String) -> Unit,
    onDismiss: () -> Unit,
) {
    val scheme = MaterialTheme.colorScheme
    val state = rememberModalBottomSheetState(skipPartiallyExpanded = true)
    ModalBottomSheet(onDismissRequest = onDismiss, sheetState = state, containerColor = scheme.surfaceContainer) {
        LazyColumn(contentPadding = PaddingValues(start = 10.dp, end = 10.dp, bottom = 28.dp), verticalArrangement = Arrangement.spacedBy(2.dp)) {
            item { Label("new session in", modifier = Modifier.padding(horizontal = 8.dp, vertical = 6.dp)) }
            items(projects, key = { "p" + it.id }) { project ->
                Column(
                    modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(12.dp)).clickable { onNew(project.worktree) }.padding(horizontal = 8.dp, vertical = 8.dp),
                ) {
                    Text(project.folder, style = MaterialTheme.typography.bodyLarge, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    Label(project.worktree)
                }
            }
            item { Label("sessions", modifier = Modifier.padding(horizontal = 8.dp, vertical = 6.dp)) }
            items(sessions, key = { it.id }) { session ->
                val status = statuses[session.id]
                SessionRow(
                    session, status, session.id == currentId,
                    closingUntil = closing[session.id],
                    onClose = if (closable(session, status)) ({ onClose(session) }) else null,
                    onUndo = { onUndo(session.id) },
                ) { onPick(session) }
            }
        }
    }
}

@Composable
fun CodeScreen(store: Store, onCollapse: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val code = store.code
    val reachable by store.reachable.collectAsStateWithLifecycle()
    val current by code.current.collectAsStateWithLifecycle()
    val newIn by code.newIn.collectAsStateWithLifecycle()
    val loaded by code.entries.collectAsStateWithLifecycle()
    val rewinding by code.rewinding.collectAsStateWithLifecycle()
    val rewindAt = rewinding?.takeIf { it.sessionId == current?.id }?.messageId
    val entries = remember(loaded, rewindAt) { before(loaded, rewindAt) }
    val statuses by code.statuses.collectAsStateWithLifecycle()
    val asks by code.asks.collectAsStateWithLifecycle()
    val questions by code.questions.collectAsStateWithLifecycle()
    val screens by code.screens.collectAsStateWithLifecycle()
    val opening by store.viewer.opening.collectAsStateWithLifecycle()
    val model by code.model.collectAsStateWithLifecycle()
    val more by code.more.collectAsStateWithLifecycle()
    val earlierLoading by code.earlierLoading.collectAsStateWithLifecycle()
    var field by remember { mutableStateOf(code.draft.value.let { TextFieldValue(it, TextRange(it.length)) }) }
    val focus = remember { FocusRequester() }
    LaunchedEffect(Unit) {
        code.replaced.collect { (text, wanted) ->
            field = TextFieldValue(text, TextRange(text.length))
            if (wanted && text.isNotEmpty()) runCatching { focus.requestFocus() }
        }
    }
    val sessions by code.sessions.collectAsStateWithLifecycle()
    val projects by code.projects.collectAsStateWithLifecycle()
    val closing by code.closing.collectAsStateWithLifecycle()
    var picking by remember { mutableStateOf(false) }
    var tuning by remember { mutableStateOf(false) }
    var dirPicking by remember { mutableStateOf(false) }
    val dictating by store.dictation.phase.collectAsStateWithLifecycle()
    var voicing by remember { mutableStateOf(false) }
    val talk = store.talk
    val talking by talk.phase.collectAsStateWithLifecycle()
    val talkLevel by talk.ear.level.collectAsStateWithLifecycle()
    val talkHeard by talk.ear.heard.collectAsStateWithLifecycle()
    val deskVoice by talk.voices.picked.collectAsStateWithLifecycle()
    val deskVoices by talk.voices.offered.collectAsStateWithLifecycle()
    val previewing by talk.voices.previewing.collectAsStateWithLifecycle()
    val voiceFailed by talk.voices.failed.collectAsStateWithLifecycle()
    val context = LocalContext.current
    val view = LocalView.current
    DisposableEffect(Unit) { onDispose { talk.end() } }
    DisposableEffect(talking != null) {
        view.keepScreenOn = talking != null
        onDispose { view.keepScreenOn = false }
    }
    val askTalkMic = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted -> if (granted) talk.start() }
    val onTalk = {
        when {
            talking != null -> talk.end()
            ContextCompat.checkSelfPermission(context, Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED -> talk.start()
            else -> askTalkMic.launch(Manifest.permission.RECORD_AUDIO)
        }
    }
    val settings by code.settings.collectAsStateWithLifecycle()
    val providers by code.providers.collectAsStateWithLifecycle()
    val directory = current?.directory ?: newIn
    val backend = current?.backend?.ifEmpty { null } ?: model?.backend ?: "claude"
    LaunchedEffect(Unit) { code.enter() }
    LaunchedEffect(backend, directory) {
        store.foreground.collectLatest { shown -> if (shown) code.watch(backend, directory) }
    }
    LaunchedEffect(Unit) {
        var away = false
        store.foreground.collect { shown ->
            if (!shown) away = true
            else if (away) runCatching { code.refresh() }
        }
    }
    val busy = current?.let { statuses[it.id]?.type == "busy" } ?: false
    val commands by code.commands.collectAsStateWithLifecycle()
    val lookingUpCommands by code.lookingUpCommands.collectAsStateWithLifecycle()
    val slash = if (backend == "claude") slashQuery(field.text) else null
    LaunchedEffect(backend, directory, slash != null) { if (slash != null) code.loadCommands(backend, directory) }
    val slashOffers = remember(slash, commands) { slash?.let { slashMatches(it, commands) }.orEmpty() }
    val attachments by code.attachments.collectAsStateWithLifecycle()
    val uploading by code.uploading.collectAsStateWithLifecycle()
    val pendingAll by code.pending.collectAsStateWithLifecycle()
    val pendingHere = pendingAll.filter { it.sessionId == current?.id }
    val settled = current != null && !busy && pendingHere.isEmpty() && screens.isEmpty() && asks.isEmpty() && questions.isEmpty()
    val stops = remember(entries, settled) { stoppedTurns(entries, settled) }
    val squash by store.prefs.squashCalls.collectAsStateWithLifecycle()
    val shown = remember(entries, squash) { if (squash) squashCalls(entries) else null }
    val openers = remember(entries) { turnOpeners(entries) }
    val picker = rememberLauncherForActivityResult(ActivityResultContracts.PickMultipleVisualMedia(8)) { uris -> code.attach(uris) }
    val files = rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) { uris -> code.attach(uris) }
    val transcript = rememberLazyListState()
    var follow by remember(current?.id) { mutableStateOf(true) }
    var pin by remember { mutableStateOf(false) }
    var pinSession by remember { mutableStateOf(current?.id) }
    LaunchedEffect(current?.id) {
        if (pinSession != null) pin = false
        pinSession = current?.id
    }
    val anchor = replyPin(screens.size + questions.size + asks.size, pendingHere.map { "s" + it.id to it.queued }, busy, entries, shown)
    val anchorNow by rememberUpdatedState(anchor)
    var wasHearing by remember { mutableStateOf(false) }
    LaunchedEffect(dictating) {
        if (wasHearing && dictating == DictationPhase.IDLE) {
            follow = true
            pin = true
        }
        wasHearing = dictating == DictationPhase.HEARING
    }
    LaunchedEffect(talking == TalkPhase.WORKING) {
        if (talking == TalkPhase.WORKING) {
            follow = true
            pin = true
        }
    }
    LaunchedEffect(transcript, current?.id) {
        transcript.interactionSource.interactions.collectLatest { interaction ->
            when (interaction) {
                is DragInteraction.Start -> follow = false
                is DragInteraction.Stop, is DragInteraction.Cancel -> {
                    withFrameNanos { }
                    snapshotFlow { transcript.isScrollInProgress }.first { !it }
                    if (transcript.firstVisibleItemIndex == 0 && transcript.firstVisibleItemScrollOffset < 120) {
                        follow = true
                        if (anchorNow?.let { transcript.showsWhole(it.key) } != true) pin = false
                    }
                }
            }
        }
    }
    val streamed = entries.lastOrNull()?.parts?.sumOf { it.text?.length ?: 0 } ?: 0
    val newest = listOf(
        entries.size, pendingHere.size, questions.size, asks.size, if (busy) 1 else 0, entries.lastOrNull()?.parts?.size ?: 0,
        screens.firstOrNull()?.sessionID.hashCode(), stops.chips.keys.hashCode(), streamed,
    )
    LaunchedEffect(current?.id, newest, anchor?.key) {
        if (!follow) return@LaunchedEffect
        val target = anchor
        if (pin && target != null) transcript.pinTop(target)
        else if (transcript.firstVisibleItemIndex != 0 || transcript.firstVisibleItemScrollOffset != 0) transcript.scrollToItem(0)
    }
    val phase = talking
    // A column gives room in the order it is written, and a weight takes what
    // is left: the message box first, then voice mode and the files, then the
    // rest. With the keyboard up and everything open at once there is not
    // enough for all of it, and the box is what must not go.
    Column(modifier = Modifier.fillMaxSize()) {
        Column(modifier = Modifier.weight(1f)) {
            Column(modifier = Modifier.weight(1f)) {
                val tunable = backend == "claude"
                SessionHeader(
                    current, chipText(model, settings, tunable), model?.maker(), reachable, onCollapse,
                    onRename = { code.rename(it) }, onPick = { picking = true }, onModel = { tuning = true },
                    talking = talking != null, onTalk = onTalk, onVoice = { voicing = true },
                )
                Banner(reachable)
                LazyColumn(
                    state = transcript,
                    modifier = Modifier.weight(1f).fillMaxWidth(),
                    reverseLayout = true,
                    contentPadding = PaddingValues(horizontal = 14.dp, vertical = 8.dp),
                    verticalArrangement = Arrangement.spacedBy(12.dp),
                ) {
                    items(screens, key = { "x" + it.sessionID }) { ask -> ScreenCard(ask) { key, text, then -> code.press(ask, key, text, then) } }
                    items(questions, key = { "q" + it.id }) { ask -> QuestionCard(ask, onAnswer = { code.answer(ask, it) }, onReject = { code.rejectQuestion(ask) }) }
                    items(asks, key = { "p" + it.id }) { ask -> PermissionCard(ask) { code.allow(ask, it) } }
                    items(pendingHere.asReversed(), key = { "s" + it.id }) { p -> PendingBubble(p.text, p.queued) { code.unqueue(p.id) } }
                    if (busy) item(key = "busy") { WorkingLine(brandOf(model?.maker()) ?: scheme.primary) }
                    val onResend: (String) -> Unit = { follow = true; pin = true; code.resend(it) }
                    val onEdit: (String, String) -> Unit = { id, text -> code.edit(id, text) }
                    val retryOf: (CodeEntry) -> (() -> Unit)? = { entry ->
                        openers[entry.info.id]?.takeIf { !busy }?.let { opener ->
                            { follow = true; pin = true; code.retry(opener.info.id, said(opener)) }
                        }
                    }
                    if (shown != null) {
                        items(shown.asReversed(), key = { it.key }) { item ->
                            when (item) {
                                is ShownEntry -> EntryView(
                                    item.entry, scheme, stops, onEdit = onEdit, onResend = onResend, onRetry = retryOf(item.entry), parts = item.parts, tail = item.tail,
                                    onRedo = onResend, opening = opening, onOpenFile = { code.openFile(it) },
                                )
                                is ShownCalls -> CallsView(item)
                            }
                        }
                    } else {
                        items(entries.asReversed(), key = { it.info.id }) { entry ->
                            EntryView(
                                entry, scheme, stops, onEdit = onEdit, onResend = onResend, onRetry = retryOf(entry), onRedo = onResend,
                                opening = opening, onOpenFile = { code.openFile(it) },
                            )
                        }
                    }
                    if (more && entries.isNotEmpty()) {
                        item(key = "earlier") {
                            Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.Center) {
                                val label = if (earlierLoading) "loading earlier messages…" else "earlier messages"
                                Chip(label, scheme.surfaceContainerHigh, scheme.onSurface, enabled = !earlierLoading) { code.earlier() }
                            }
                        }
                    }
                    if (entries.isEmpty()) {
                        item(key = "empty") {
                            Label(if (current == null) "new session in ${folderOf(newIn)}" else "nothing here yet")
                        }
                    }
                }
                BackgroundLine(inBackground(current))
                Notice(store, Modifier.padding(horizontal = 14.dp))
                if (slash != null) SlashMenu(slashOffers, lookingUpCommands) { picked ->
                    val text = slashPicked(picked)
                    field = TextFieldValue(text, TextRange(text.length))
                    code.draft.value = text
                }
                if (rewindAt != null) EditingLine { code.cancelEdit() }
            }
            if (phase != null) TalkPanel(phase, talkLevel, talkHeard, onEnd = { talk.end() }, onAct = { talk.act() })
            if (attachments.isNotEmpty() || uploading) AttachmentRow(attachments, uploading, onDetach = { code.detach(it) }, onStop = { code.stopUploads() })
        }
        // Nothing takes the message box away: with voice mode stuck, it was the
        // only way into every session, and it was gone (2026-12-22).
        Composer(
            field, focus, busy, reachable, attached = attachments.isNotEmpty(), uploading,
            onChange = { field = it; code.draft.value = it.text },
            onSend = { follow = true; pin = !busy; code.send(field.text) },
            onStop = { code.stop() },
            onPicture = { picker.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly)) },
            onFile = { files.launch(arrayOf("*/*")) },
            dictating = dictating,
            talking = phase != null,
            onSpoken = { audio ->
                if (audio == null) store.report(IllegalStateException("nothing recorded; hold on a little longer"))
                else store.dictation.hear(audio, code.boxKey)
            },
            onDrop = { store.dictation.drop() },
            onRetry = { store.dictation.send(code.boxKey) },
        )
    }
    if (tuning) {
        val models = remember(providers, current?.backend, current?.live != null, settings.providerID) { code.modelChoices() }
        LaunchedEffect(Unit) { talk.voices.load() }
        DisposableEffect(Unit) { onDispose { talk.voices.stopPreview() } }
        TuneSheet(
            models, model, settings, tunable = backend == "claude",
            directory = directory,
            tokens = entries.lastOrNull { it.info.role == "assistant" && it.info.tokens != null }?.info?.tokens,
            voice = VoicePick(deskVoice, deskVoices, previewing, voiceFailed) { talk.voices.pick(it) },
            onModel = { code.pickModel(it) },
            onEffort = { code.pickEffort(it) },
            onMode = { code.pickMode(it) },
            onPickDir = { tuning = false; dirPicking = true },
            onDismiss = { tuning = false },
        )
    }
    if (voicing) VoiceSheet(store) { voicing = false }
    if (dirPicking) {
        DirPickerSheet(
            store = store,
            onPick = { dir -> dirPicking = false; code.changeDir(dir) },
            onDismiss = { dirPicking = false },
        )
    }
    if (picking) {
        SessionSheet(
            sessions, projects, statuses, current?.id,
            closing = closing,
            closable = code::closable,
            onClose = { code.close(it) },
            onUndo = { code.undoClose(it) },
            onPick = { code.open(it); picking = false },
            onNew = { code.startNew(it); picking = false },
            onDismiss = { picking = false },
        )
    }
}

private const val USAGE_POLL_MS = 60_000L

@Composable
private fun UsagePanel(store: Store) {
    val scheme = MaterialTheme.colorScheme
    val usage by store.code.usage.collectAsStateWithLifecycle()
    var failed by remember { mutableStateOf(false) }
    var now by remember { mutableLongStateOf(System.currentTimeMillis()) }
    LaunchedEffect(Unit) {
        while (true) {
            try {
                store.code.refreshUsage()
                failed = false
            } catch (err: CancellationException) {
                throw err
            } catch (err: Exception) {
                failed = true
            }
            now = System.currentTimeMillis()
            delay(USAGE_POLL_MS)
        }
    }
    val exact by store.prefs.usageExact.collectAsStateWithLifecycle()
    val zone = remember { ZoneId.systemDefault() }
    val current = usage
    Column(
        modifier = Modifier.fillMaxWidth().padding(start = 14.dp, end = 14.dp, bottom = 8.dp)
            .clip(RoundedCornerShape(16.dp)).background(scheme.surfaceContainerLow)
            .clickable {
                now = System.currentTimeMillis()
                store.prefs.setUsageExact(!exact)
            }
            .padding(horizontal = 14.dp, vertical = 10.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp),
    ) {
        if (current == null) {
            Label(if (failed) "limits · the desktop did not answer" else "limits · asking the desktop")
            return@Column
        }
        current.claude.limits.forEach { limit ->
            Meter("claude ${limit.label}", usageValue(limit, now, zone, exact), usageShare(limit), critical = usageCritical(limit))
        }
        staleLabel(current.claude.error, current.claude.at, zone)?.let { Label("claude · $it", color = scheme.error) }
        val deepseek = current.deepseek
        Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            Label("deepseek")
            Label(deepseekValue(deepseek), color = if (deepseek.balances.isEmpty() || !deepseek.available) scheme.error else scheme.outline)
        }
        if (deepseek.balances.isNotEmpty()) staleLabel(deepseek.error, deepseek.at, zone)?.let { Label("deepseek · $it", color = scheme.error) }
        if (failed) Label("the desktop did not answer · showing the last numbers", color = scheme.error)
    }
}

@Composable
fun SessionsScreen(store: Store, onOpenSession: () -> Unit, onCollapse: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val reachable by store.reachable.collectAsStateWithLifecycle()
    val statuses by store.code.statuses.collectAsStateWithLifecycle()
    val closing by store.code.closing.collectAsStateWithLifecycle()
    val closed by store.code.closed.collectAsStateWithLifecycle()
    val shared by store.code.shared.collectAsStateWithLifecycle()
    val uploading by store.code.uploading.collectAsStateWithLifecycle()
    var query by rememberSaveable { mutableStateOf("") }
    var showClosed by remember { mutableStateOf(!store.prefs.hideClosed.value) }
    var found by remember { mutableStateOf<List<CodeSession>?>(null) }
    var failed by remember { mutableStateOf(false) }
    LaunchedEffect(query, closed) {
        if (query.isNotBlank()) delay(350)
        try {
            found = store.code.find(query.trim())
            failed = false
        } catch (err: CancellationException) {
            throw err
        } catch (err: Exception) {
            failed = true
        }
    }
    Column(modifier = Modifier.fillMaxSize()) {
        ScreenHeader("sessions", reachable, onCollapse)
        shared?.let { what ->
            Row(
                modifier = Modifier.fillMaxWidth().padding(start = 20.dp, end = 14.dp, bottom = 6.dp),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                if (uploading) CircularProgressIndicator(strokeWidth = 2.dp, modifier = Modifier.size(14.dp))
                Label("pick a session for $what", modifier = Modifier.weight(1f), color = scheme.primary)
                Chip("new session", scheme.primaryContainer, scheme.onPrimaryContainer) {
                    store.code.startNew()
                    onOpenSession()
                }
            }
            Notice(store, Modifier.padding(horizontal = 14.dp))
        }
        UsagePanel(store)
        OutlinedTextField(
            value = query,
            onValueChange = { query = it },
            placeholder = { Text("a phrase or subject, across every session") },
            singleLine = true,
            shape = RoundedCornerShape(24.dp),
            colors = OutlinedTextFieldDefaults.colors(focusedBorderColor = scheme.primary, unfocusedBorderColor = scheme.outlineVariant),
            modifier = Modifier.fillMaxWidth().padding(horizontal = 14.dp),
        )
        val list = found
        val shown = if (showClosed) list else list?.filter { active(it, statuses[it.id]) }
        val hidden = (list?.size ?: 0) - (shown?.size ?: 0)
        Row(
            modifier = Modifier.fillMaxWidth().padding(start = 20.dp, end = 14.dp, top = 4.dp, bottom = 4.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Label(
                when {
                    failed -> "the desktop did not answer"
                    shown == null -> "searching"
                    query.isBlank() -> "${shown.size} ${if (showClosed) "sessions" else "open"} · latest activity first"
                    else -> "${shown.size} mention it · latest activity first"
                },
                modifier = Modifier.weight(1f),
            )
            if (showClosed || hidden > 0) {
                Chip(if (showClosed) "hide closed" else "+$hidden closed", scheme.surfaceContainerHigh, scheme.onSurface) { showClosed = !showClosed }
            }
        }
        LazyColumn(
            modifier = Modifier.weight(1f).fillMaxWidth(),
            contentPadding = PaddingValues(start = 10.dp, end = 10.dp, bottom = 12.dp),
            verticalArrangement = Arrangement.spacedBy(2.dp),
        ) {
            items(shown ?: emptyList(), key = { it.id }) { session ->
                val status = statuses[session.id]
                SessionRow(
                    session, status,
                    closingUntil = closing[session.id],
                    onClose = if (store.code.closable(session, status)) ({ store.code.close(session) }) else null,
                    onUndo = { store.code.undoClose(session.id) },
                ) {
                    store.code.open(session)
                    onOpenSession()
                }
            }
        }
    }
}
