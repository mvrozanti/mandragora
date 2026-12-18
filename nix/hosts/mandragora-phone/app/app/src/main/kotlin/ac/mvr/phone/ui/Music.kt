package ac.mvr.phone.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Pause
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.text.TextRange
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.input.TextFieldValue
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import ac.mvr.phone.state.Store
import androidx.lifecycle.compose.collectAsStateWithLifecycle

@OptIn(ExperimentalFoundationApi::class)
@Composable
fun MusicScreen(store: Store, onCollapse: () -> Unit, onFind: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val now by store.now.collectAsStateWithLifecycle()
    val reachable by store.reachable.collectAsStateWithLifecycle()
    val volume by store.volume.collectAsStateWithLifecycle()
    val lyrics by store.lyrics.collectAsStateWithLifecycle()
    val lyricsBusy by store.lyricsBusy.collectAsStateWithLifecycle()
    val busy by store.busy.collectAsStateWithLifecycle()
    val cover by store.cover.collectAsStateWithLifecycle()
    val repeat by store.repeatMode.collectAsStateWithLifecycle()
    var showLyrics by remember { mutableStateOf(false) }
    val settled by store.coverSettled.collectAsStateWithLifecycle()
    var editing by remember { mutableStateOf<String?>(null) }
    val haptic = LocalHapticFeedback.current

    Column(modifier = Modifier.fillMaxSize()) {
        ScreenHeader("music", reachable, onCollapse)
        Banner(reachable)
        Column(modifier = Modifier.padding(horizontal = 14.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
            VolumeBar(volume, enabled = reachable, onDrag = store::dragSinkVolume) {
                store.setSinkMutedAsync(volume.sink?.muted != true)
            }
            OwnerSwitch(now, deskReachable = reachable, busy = busy) { store.takeOver(it) }
            DesktopMediaLine(store)
            Notice(store)
        }
        Column(
            modifier = Modifier.weight(1f).fillMaxWidth().padding(horizontal = 22.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            Box(modifier = Modifier.weight(1f).fillMaxWidth().padding(vertical = 10.dp), contentAlignment = Alignment.Center) {
                if (cover == null && settled) {
                    LyricsPane(lyrics, now.elapsed, lyricsBusy, Modifier.fillMaxSize())
                } else if (cover == null) {
                    Box(modifier = Modifier.fillMaxSize())
                } else if (showLyrics) {
                    LyricsPane(lyrics, now.elapsed, lyricsBusy, Modifier.fillMaxSize().clickable { showLyrics = false })
                } else {
                    Cover(
                        cover,
                        Modifier
                            .fillMaxHeight()
                            .aspectRatio(1f, matchHeightConstraintsFirst = true)
                            .widthIn(max = 300.dp)
                            .clip(RoundedCornerShape(20.dp))
                            .clickable { showLyrics = true },
                    )
                }
            }
            Column(horizontalAlignment = Alignment.CenterHorizontally) {
                if (editing == "title") {
                    TagEditor(now.title, "title", onSave = { store.retag("title", it); editing = null }, onCancel = { editing = null })
                } else {
                    Text(
                        now.title,
                        style = MaterialTheme.typography.headlineMedium,
                        textAlign = TextAlign.Center,
                        maxLines = 2,
                        overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.combinedClickable(
                            onClick = {},
                            onLongClickLabel = "edit title",
                            onLongClick = { haptic.performHapticFeedback(HapticFeedbackType.LongPress); editing = "title" },
                        ),
                    )
                }
                if (editing == "artist") {
                    TagEditor(now.artist ?: "", "artist", onSave = { store.retag("artist", it); editing = null }, onCancel = { editing = null })
                } else {
                    val artist = now.artist
                    Text(
                        if (artist.isNullOrBlank()) "add artist" else artist,
                        style = MaterialTheme.typography.bodyLarge,
                        color = if (artist.isNullOrBlank()) scheme.onSurfaceVariant.copy(alpha = 0.5f) else scheme.onSurfaceVariant,
                        textAlign = TextAlign.Center,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                        modifier = Modifier.combinedClickable(
                            onClick = {},
                            onLongClickLabel = "edit artist",
                            onLongClick = { haptic.performHapticFeedback(HapticFeedbackType.LongPress); editing = "artist" },
                        ),
                    )
                }
            }
            ProgressRow(now) { store.seek(it) }
            Transport(now, repeat, onToggle = store::togglePlay, onNext = store::next, onPrevious = store::previous, onRepeat = store::cycleRepeat)
            Label(now.next?.let { "next · $it" } ?: "")
        }
        FindBar(onFind)
    }
}

@Composable
private fun FindBar(onFind: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    Box(
        modifier = Modifier.fillMaxWidth().background(scheme.surfaceContainerLow).padding(top = 8.dp, bottom = 14.dp),
        contentAlignment = Alignment.Center,
    ) {
        Row(
            modifier = Modifier
                .clip(RoundedCornerShape(999.dp))
                .background(scheme.surfaceContainerHigh)
                .clickable(onClick = onFind)
                .padding(horizontal = 22.dp, vertical = 12.dp),
            horizontalArrangement = Arrangement.spacedBy(8.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Icon(Icons.Filled.Search, null, tint = scheme.onSurface, modifier = Modifier.size(18.dp))
            Text("play something", style = MaterialTheme.typography.bodyLarge)
        }
    }
}

@Composable
private fun TagEditor(value: String, label: String, onSave: (String) -> Unit, onCancel: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    var field by remember { mutableStateOf(TextFieldValue(value, TextRange(value.length))) }
    val focus = remember { FocusRequester() }
    LaunchedEffect(Unit) { runCatching { focus.requestFocus() } }
    BackHandler(onBack = onCancel)
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.spacedBy(2.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        OutlinedTextField(
            value = field,
            onValueChange = { field = it.copy(text = it.text.replace('\n', ' ')) },
            textStyle = MaterialTheme.typography.headlineSmall,
            placeholder = { Text(label) },
            singleLine = true,
            shape = RoundedCornerShape(14.dp),
            keyboardOptions = KeyboardOptions(capitalization = KeyboardCapitalization.Sentences, imeAction = ImeAction.Done),
            keyboardActions = KeyboardActions(onDone = { onSave(field.text) }),
            colors = OutlinedTextFieldDefaults.colors(focusedBorderColor = scheme.primary, unfocusedBorderColor = scheme.outlineVariant),
            modifier = Modifier.weight(1f).focusRequester(focus),
        )
        IconButton(onClick = { onSave(field.text) }) { Icon(Icons.Filled.Check, "save", tint = scheme.primary) }
        IconButton(onClick = onCancel) { Icon(Icons.Filled.Close, "cancel", tint = scheme.onSurfaceVariant) }
    }
}

@Composable
fun MusicCard(store: Store, onOpen: (String) -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val now by store.now.collectAsStateWithLifecycle()
    val reachable by store.reachable.collectAsStateWithLifecycle()
    val volume by store.volume.collectAsStateWithLifecycle()
    val cover by store.cover.collectAsStateWithLifecycle()
    val place = if (now.phoneOwns) "on the phone" else "on the desktop"
    val state = if (now.playing) "playing" else "paused"
    HomeCard(
        key = "music", store = store,
        header = { expanded, onToggle -> CardHeader("music", now.next?.let { "next · $it" }, expanded, onToggle) { onOpen("music") } },
    ) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.spacedBy(12.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Box(
                modifier = Modifier.size(52.dp).clip(CircleShape).background(scheme.primary).clickable(onClick = store::togglePlay),
                contentAlignment = Alignment.Center,
            ) {
                Icon(if (now.playing) Icons.Filled.Pause else Icons.Filled.PlayArrow, if (now.playing) "pause" else "play", tint = scheme.onPrimary, modifier = Modifier.size(28.dp))
            }
            Row(
                modifier = Modifier.weight(1f).clip(RoundedCornerShape(12.dp)).clickable { onOpen("music") },
                horizontalArrangement = Arrangement.spacedBy(12.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Cover(cover, Modifier.size(56.dp), corner = 12.dp)
                Column(modifier = Modifier.weight(1f)) {
                    Text(now.title, style = MaterialTheme.typography.titleMedium, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    Text(now.artist ?: "", style = MaterialTheme.typography.bodyMedium, color = scheme.onSurfaceVariant, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    Label("$state $place" + if (reachable) "" else " · desktop unreachable")
                }
            }
        }
        DesktopMediaLine(store)
        VolumeBar(volume, enabled = reachable, onDrag = store::dragSinkVolume) {
            store.setSinkMutedAsync(volume.sink?.muted != true)
        }
    }
}
