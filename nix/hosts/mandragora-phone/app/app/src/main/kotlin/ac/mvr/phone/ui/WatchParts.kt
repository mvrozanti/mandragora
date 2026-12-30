package ac.mvr.phone.ui

import android.content.Context
import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Check
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import ac.mvr.phone.logic.onceHint
import ac.mvr.phone.net.WatchTrigger
import java.time.Instant

internal fun agoIso(iso: String?): String {
    val ms = iso?.let { runCatching { Instant.parse(it).toEpochMilli() }.getOrNull() } ?: return ""
    val seconds = (System.currentTimeMillis() - ms) / 1000
    return when {
        seconds < 60 -> "now"
        seconds < 3600 -> "${seconds / 60} m ago"
        seconds < 86400 -> "${seconds / 3600} h ago"
        else -> "${seconds / 86400} d ago"
    }
}

private fun openLink(context: Context, link: String?) {
    if (link.isNullOrBlank()) return
    runCatching { context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(link)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) }
}

internal fun WatchTrigger.meta(): String {
    val parts = ArrayList<String>()
    agoIso(receivedAt ?: occurredAt).takeIf { it.isNotEmpty() }?.let { parts.add(it) }
    aiVerdict?.let { parts.add(it.lowercase()) }
    return parts.joinToString(" · ")
}

internal val ButtonText = TextStyle(fontSize = 13.sp, fontWeight = FontWeight.Medium)

@Composable
internal fun Spinner() {
    CircularProgressIndicator(strokeWidth = 2.dp, modifier = Modifier.size(18.dp))
}

@Composable
internal fun CheckButton(enabled: Boolean, onTap: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    Box(
        modifier = Modifier
            .size(44.dp)
            .alpha(if (enabled) 1f else 0.4f)
            .clip(CircleShape)
            .border(1.dp, scheme.outlineVariant, CircleShape)
            .clickable(enabled = enabled, onClick = onTap),
        contentAlignment = Alignment.Center,
    ) {
        Icon(Icons.Filled.Check, "accept", tint = scheme.primary, modifier = Modifier.size(20.dp))
    }
}

@Composable
internal fun TonalButton(text: String, enabled: Boolean, onTap: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    Box(
        modifier = Modifier
            .heightIn(min = 36.dp)
            .alpha(if (enabled) 1f else 0.4f)
            .clip(RoundedCornerShape(999.dp))
            .background(scheme.surfaceContainerHigh)
            .clickable(enabled = enabled, onClick = onTap)
            .padding(horizontal = 12.dp, vertical = 8.dp),
        contentAlignment = Alignment.Center,
    ) {
        Text(text, style = ButtonText, color = scheme.onSurface, maxLines = 1)
    }
}

// Two halves of one switch, the chosen one filled, with what it means beside it.
@Composable
internal fun OnceOrRepeat(once: Boolean, enabled: Boolean, modifier: Modifier = Modifier, onPick: (Boolean) -> Unit) {
    val scheme = MaterialTheme.colorScheme
    Row(modifier = modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(10.dp), verticalAlignment = Alignment.CenterVertically) {
        Row(modifier = Modifier.alpha(if (enabled) 1f else 0.4f).clip(RoundedCornerShape(999.dp)).background(scheme.surfaceContainerHigh)) {
            listOf(true to "once", false to "repeat").forEach { (value, word) ->
                val picked = value == once
                Box(
                    modifier = Modifier
                        .heightIn(min = 44.dp)
                        .clip(RoundedCornerShape(999.dp))
                        .background(if (picked) scheme.primary else scheme.surfaceContainerHigh)
                        .selectable(selected = picked, enabled = enabled, role = Role.RadioButton) { if (!picked) onPick(value) }
                        .padding(horizontal = 18.dp),
                    contentAlignment = Alignment.Center,
                ) {
                    Text(word, style = ButtonText.copy(fontSize = 14.sp), color = if (picked) scheme.onPrimary else scheme.onSurface, maxLines = 1)
                }
            }
        }
        Label(onceHint(once), modifier = Modifier.weight(1f))
    }
}

// A trigger's title, which opens its link, with whatever the caller puts under it.
@Composable
internal fun TriggerText(trigger: WatchTrigger, modifier: Modifier, content: @Composable () -> Unit) {
    val context = LocalContext.current
    Column(
        modifier = modifier.clip(RoundedCornerShape(10.dp)).clickable(enabled = !trigger.link.isNullOrBlank()) { openLink(context, trigger.link) },
        verticalArrangement = Arrangement.spacedBy(2.dp),
    ) {
        Text(trigger.title ?: "(no title)", style = MaterialTheme.typography.bodyLarge, maxLines = 2, overflow = TextOverflow.Ellipsis)
        content()
    }
}

// The full line: the home card (with the watch's name) and the watch's page (with summary and reason).
@Composable
internal fun TriggerLine(trigger: WatchTrigger, showWatcher: Boolean, onAccept: (() -> Unit)?, acceptEnabled: Boolean = true) {
    val scheme = MaterialTheme.colorScheme
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.spacedBy(10.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        TriggerText(trigger, Modifier.weight(1f)) {
            val summary = trigger.summary?.trim().orEmpty()
            val small = MaterialTheme.typography.bodySmall
            if (summary.isNotEmpty() && !showWatcher) Text(summary, style = small, color = scheme.onSurfaceVariant, maxLines = 3, overflow = TextOverflow.Ellipsis)
            val reason = trigger.aiReason
            if (!reason.isNullOrBlank() && !showWatcher) Text("why: $reason", style = small, color = scheme.onSurfaceVariant, maxLines = 2, overflow = TextOverflow.Ellipsis)
            val head = if (showWatcher) listOfNotNull(trigger.watcherName, trigger.meta().ifEmpty { null }).joinToString(" · ") else trigger.meta()
            if (head.isNotEmpty()) Label(head)
        }
        when {
            trigger.ackedAt != null -> Label("accepted")
            onAccept != null -> CheckButton(acceptEnabled, onAccept)
        }
    }
}
