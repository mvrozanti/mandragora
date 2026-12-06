package ac.mvr.phone.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import ac.mvr.phone.state.Store
import androidx.lifecycle.compose.collectAsStateWithLifecycle

@Composable
fun BluetoothCard(store: Store) {
    val state by store.bluetooth.state.collectAsStateWithLifecycle()
    val reachable by store.reachable.collectAsStateWithLifecycle()
    val scheme = MaterialTheme.colorScheme
    val on = state?.on
    val subtitle = when {
        !reachable -> "desktop unreachable"
        on == null -> "unavailable"
        on -> "on"
        else -> "off"
    }
    val enabled = reachable && on != null
    HomeCard(
        key = "bluetooth", store = store,
        header = { expanded, onToggle -> CardHeader("bluetooth", subtitle, expanded, onToggle) },
    ) {
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(14.dp))
                .background(if (on == true) scheme.primary else scheme.surfaceContainerHigh)
                .clickable(enabled = enabled, onClick = { store.bluetooth.toggle() })
                .padding(vertical = 14.dp, horizontal = 12.dp),
            contentAlignment = Alignment.Center,
        ) {
            Text(
                if (on == true) "bluetooth on · tap to turn off" else "bluetooth off · tap to turn on",
                style = MaterialTheme.typography.titleSmall,
                color = when {
                    on == true -> scheme.onPrimary
                    enabled -> scheme.onSurface
                    else -> scheme.outline
                },
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
        }
    }
}
