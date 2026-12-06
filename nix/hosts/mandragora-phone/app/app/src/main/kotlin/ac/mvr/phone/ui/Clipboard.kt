package ac.mvr.phone.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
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
import ac.mvr.phone.state.Store
import androidx.lifecycle.compose.collectAsStateWithLifecycle

@Composable
fun ClipboardCard(store: Store, onOpen: (String) -> Unit) {
    val state by store.clipboard.state.collectAsStateWithLifecycle()
    val mirror by store.prefs.clipboardMirror.collectAsStateWithLifecycle()
    val subtitle = when {
        state == null -> "waiting for the desktop"
        mirror -> "mirroring the desktop"
        else -> "on the desktop"
    }
    HomeCard(
        key = "clipboard", store = store,
        header = { expanded, onToggle -> CardHeader("clipboard", subtitle, expanded, onToggle) { onOpen("clipboard") } },
    ) {
        val text = state?.text.orEmpty()
        Text(
            text.ifBlank { "nothing on the desktop clipboard" },
            style = MaterialTheme.typography.bodyMedium,
            color = if (text.isBlank()) MaterialTheme.colorScheme.outline else MaterialTheme.colorScheme.onSurface,
            maxLines = 3,
            overflow = TextOverflow.Ellipsis,
        )
    }
}

@Composable
private fun Pill(text: String, enabled: Boolean = true, busy: Boolean = false, onTap: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    Box(
        modifier = Modifier
            .clip(RoundedCornerShape(14.dp))
            .background(scheme.secondaryContainer)
            .clickable(enabled = enabled && !busy, onClick = onTap)
            .padding(horizontal = 16.dp, vertical = 12.dp),
        contentAlignment = Alignment.Center,
    ) {
        Text(text, style = MaterialTheme.typography.labelLarge, color = scheme.onSecondaryContainer, maxLines = 1, overflow = TextOverflow.Ellipsis)
    }
}

@Composable
fun ClipboardScreen(store: Store, onCollapse: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val reachable by store.reachable.collectAsStateWithLifecycle()
    val state by store.clipboard.state.collectAsStateWithLifecycle()
    val pushing by store.clipboard.pushing.collectAsStateWithLifecycle()
    val copied by store.clipboard.copied.collectAsStateWithLifecycle()
    var draft by rememberSaveable { mutableStateOf("") }

    LaunchedEffect(Unit) {
        runCatching { store.clipboard.refresh() }
    }

    Column(modifier = Modifier.fillMaxSize()) {
        ScreenHeader("clipboard", reachable, onCollapse)
        Banner(reachable)
        Column(
            modifier = Modifier.weight(1f).fillMaxWidth().verticalScroll(rememberScrollState()).padding(horizontal = 14.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            Column(
                modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(20.dp)).background(scheme.surfaceContainerLow).padding(horizontal = 16.dp, vertical = 14.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                Label("on the desktop")
                val text = state?.text.orEmpty()
                Text(
                    text.ifBlank { "nothing here" },
                    style = MaterialTheme.typography.bodyLarge,
                    color = if (text.isBlank()) scheme.outline else scheme.onSurface,
                )
                Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    Pill(if (copied) "copied" else "copy to the phone", enabled = text.isNotEmpty() && !copied, busy = copied) { store.clipboard.copyToPhone() }
                    Pill("refresh") { store.act { store.clipboard.refresh() } }
                }
            }
            Column(
                modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(20.dp)).background(scheme.surfaceContainerLow).padding(horizontal = 16.dp, vertical = 14.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                Label("send to the desktop")
                OutlinedTextField(
                    value = draft,
                    onValueChange = { draft = it },
                    placeholder = { Text("text for the desktop", style = MaterialTheme.typography.bodyLarge) },
                    minLines = 3,
                    textStyle = MaterialTheme.typography.bodyLarge,
                    shape = RoundedCornerShape(16.dp),
                    colors = OutlinedTextFieldDefaults.colors(
                        focusedBorderColor = scheme.primary,
                        unfocusedBorderColor = scheme.outlineVariant,
                        focusedContainerColor = scheme.surface,
                        unfocusedContainerColor = scheme.surface,
                    ),
                    modifier = Modifier.fillMaxWidth(),
                )
                Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    Pill("set on the desktop", enabled = draft.isNotBlank() && reachable, busy = pushing) { store.clipboard.set(draft) }
                    Pill("from the phone", enabled = reachable) {
                        store.clipboard.readPhone()?.let { draft = it }
                    }
                }
            }
            Text(
                "turn on the mirror in settings to follow the desktop into the phone's clipboard",
                style = MaterialTheme.typography.bodyMedium,
                color = scheme.outline,
                modifier = Modifier.padding(horizontal = 6.dp),
            )
        }
        Notice(store, Modifier.padding(horizontal = 14.dp, vertical = 10.dp))
    }
}
