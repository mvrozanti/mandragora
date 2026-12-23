package ac.mvr.phone.ui

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ChevronRight
import androidx.compose.material.icons.filled.ExpandMore
import androidx.compose.material.icons.filled.SystemUpdate
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.compositionLocalOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.rotate
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import ac.mvr.phone.state.Store
import ac.mvr.phone.state.UpdatePhase
import androidx.lifecycle.compose.collectAsStateWithLifecycle

@Composable
fun Label(text: String, modifier: Modifier = Modifier, color: Color = MaterialTheme.colorScheme.outline) {
    Text(text.uppercase(), style = MaterialTheme.typography.labelSmall, color = color, modifier = modifier, maxLines = 1, overflow = TextOverflow.Ellipsis)
}

@Composable
fun StatusDot(ok: Boolean, modifier: Modifier = Modifier) {
    Box(modifier = modifier.size(8.dp).clip(CircleShape).background(if (ok) Color(0xFF4EC17D) else MaterialTheme.colorScheme.error))
}

@Composable
fun Notice(store: Store, modifier: Modifier = Modifier) {
    val text by store.notice.collectAsStateWithLifecycle()
    var shown by remember { mutableStateOf("") }
    if (text != null) shown = text!!
    val alpha by animateFloatAsState(if (text != null) 1f else 0f, tween(600), label = "notice")
    Text(
        shown,
        style = MaterialTheme.typography.labelMedium,
        color = MaterialTheme.colorScheme.error,
        textAlign = TextAlign.Center,
        maxLines = 1,
        overflow = TextOverflow.Ellipsis,
        modifier = modifier.fillMaxWidth().heightIn(min = 18.dp).alpha(alpha),
    )
}

val LocalChecking = compositionLocalOf { false }
val LocalVpnOff = compositionLocalOf { false }
val LocalOpenTailscale = compositionLocalOf<() -> Unit> { {} }

@Composable
fun Banner(reachable: Boolean) {
    if (reachable || LocalChecking.current) return
    val scheme = MaterialTheme.colorScheme
    val vpnOff = LocalVpnOff.current
    val open = LocalOpenTailscale.current
    Text(
        if (vpnOff) "Tailscale is off on this phone · tap to turn it on" else "desktop unreachable · the phone keeps playing",
        style = MaterialTheme.typography.bodyMedium,
        color = scheme.onSurface,
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 14.dp)
            .padding(bottom = 8.dp)
            .clip(RoundedCornerShape(12.dp))
            .background(scheme.error.copy(alpha = 0.15f))
            .border(1.dp, scheme.error, RoundedCornerShape(12.dp))
            .clickable(enabled = vpnOff, onClick = open)
            .padding(horizontal = 12.dp, vertical = 10.dp),
    )
}

@Composable
fun Reachability(reachable: Boolean) {
    if (!reachable && LocalChecking.current) Box(modifier = Modifier.size(8.dp).clip(CircleShape).border(1.dp, MaterialTheme.colorScheme.outline, CircleShape)) else StatusDot(reachable)
}

@Composable
fun ScreenHeader(title: String, reachable: Boolean, onCollapse: () -> Unit) {
    Row(
        modifier = Modifier.fillMaxWidth().padding(horizontal = 12.dp, vertical = 6.dp),
        horizontalArrangement = Arrangement.SpaceBetween,
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Row(
            modifier = Modifier.clip(RoundedCornerShape(12.dp)).clickable(onClick = onCollapse).padding(horizontal = 6.dp, vertical = 6.dp),
            horizontalArrangement = Arrangement.spacedBy(4.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Icon(Icons.Filled.ExpandMore, "home", modifier = Modifier.size(24.dp))
            Text(title, style = MaterialTheme.typography.titleLarge)
        }
        Reachability(reachable)
    }
}

@Composable
fun CardHeader(
    name: String,
    subtitle: String?,
    expanded: Boolean,
    onToggle: () -> Unit,
    onOpen: (() -> Unit)? = null,
) {
    val scheme = MaterialTheme.colorScheme
    val turn by animateFloatAsState(if (expanded) 180f else 0f, label = "cardChevron")
    // The name and its chevron stay unweighted so the Row measures them before the subtitle:
    // a weighted toggle was measured last and a long subtitle squeezed it to zero width.
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(10.dp))
            .clickable(onClickLabel = if (expanded) "collapse" else "expand", onClick = onToggle),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text(name, style = MaterialTheme.typography.titleMedium, maxLines = 1, modifier = Modifier.padding(vertical = 2.dp))
        Icon(
            Icons.Filled.ExpandMore,
            null,
            tint = scheme.outline,
            modifier = Modifier.size(18.dp).rotate(turn),
        )
        Spacer(Modifier.weight(1f))
        if (subtitle != null || onOpen != null) {
            Row(
                modifier = Modifier
                    .clip(RoundedCornerShape(10.dp))
                    .then(if (onOpen != null) Modifier.clickable(onClickLabel = "open", onClick = onOpen) else Modifier)
                    .padding(start = 8.dp, top = 2.dp, bottom = 2.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                if (subtitle != null) Label(subtitle, Modifier.weight(1f, fill = false))
                if (onOpen != null) Icon(Icons.Filled.ChevronRight, null, tint = scheme.outline, modifier = Modifier.size(20.dp))
            }
        }
    }
}

@Composable
fun HomeCard(
    key: String,
    store: Store,
    header: @Composable (expanded: Boolean, onToggle: () -> Unit) -> Unit,
    content: @Composable ColumnScope.() -> Unit,
) {
    val collapsed by store.prefs.collapsedCards.collectAsStateWithLifecycle()
    val expanded = key !in collapsed
    Column(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(20.dp))
            .background(MaterialTheme.colorScheme.surfaceContainerLow)
            .padding(horizontal = 16.dp, vertical = 14.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        header(expanded) { store.prefs.setCardCollapsed(key, expanded) }
        AnimatedVisibility(visible = expanded) {
            Column(verticalArrangement = Arrangement.spacedBy(12.dp), content = content)
        }
    }
}

@Composable
fun UpdateCard(store: Store) {
    val build by store.update.available.collectAsStateWithLifecycle()
    val phase by store.update.phase.collectAsStateWithLifecycle()
    val ready = build ?: return
    val scheme = MaterialTheme.colorScheme
    val tint = scheme.onTertiaryContainer
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(16.dp))
            .background(scheme.tertiaryContainer)
            .clickable(enabled = phase == UpdatePhase.Idle) { store.update.install() }
            .padding(horizontal = 16.dp, vertical = 12.dp),
        horizontalArrangement = Arrangement.spacedBy(12.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Icon(Icons.Filled.SystemUpdate, null, tint = tint, modifier = Modifier.size(22.dp))
        Column(modifier = Modifier.weight(1f)) {
            Text("install update", style = MaterialTheme.typography.titleSmall, color = tint)
            Text(ready.versionName, style = MaterialTheme.typography.labelSmall, color = tint.copy(alpha = 0.7f), maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
        when (val p = phase) {
            is UpdatePhase.Downloading -> CircularProgressIndicator(
                progress = { p.fraction },
                color = tint,
                trackColor = tint.copy(alpha = 0.2f),
                strokeWidth = 2.dp,
                modifier = Modifier.size(20.dp),
            )
            UpdatePhase.Verifying, UpdatePhase.Installing -> CircularProgressIndicator(
                color = tint,
                trackColor = tint.copy(alpha = 0.2f),
                strokeWidth = 2.dp,
                modifier = Modifier.size(20.dp),
            )
            UpdatePhase.Idle -> Icon(Icons.Filled.ChevronRight, null, tint = tint, modifier = Modifier.size(20.dp))
        }
    }
}
