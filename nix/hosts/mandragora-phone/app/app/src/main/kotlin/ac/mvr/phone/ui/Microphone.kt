package ac.mvr.phone.ui

import ac.mvr.phone.logic.micLine
import ac.mvr.phone.state.Store
import android.Manifest
import android.content.pm.PackageManager
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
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
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import androidx.lifecycle.compose.collectAsStateWithLifecycle

@Composable
fun MicrophoneCard(store: Store) {
    val state by store.mic.state.collectAsStateWithLifecycle()
    val reachable by store.reachable.collectAsStateWithLifecycle()
    val scheme = MaterialTheme.colorScheme
    val on = state != null
    val enabled = on || reachable
    val tap = rememberMicSwitch(store)
    val subtitle = state?.let { micLine(it.receiving, it.listeners) } ?: if (reachable) "off" else "desktop unreachable"
    HomeCard(
        key = "mic", store = store,
        header = { expanded, onToggle -> CardHeader("microphone", subtitle, expanded, onToggle) },
    ) {
        Box(
            modifier = Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(14.dp))
                .background(if (on) scheme.primary else scheme.surfaceContainerHigh)
                .clickable(enabled = enabled, onClick = tap)
                .padding(vertical = 14.dp, horizontal = 12.dp),
            contentAlignment = Alignment.Center,
        ) {
            Text(
                if (on) "desktop's microphone · tap to turn off" else "use this phone as the desktop's microphone",
                style = MaterialTheme.typography.titleSmall,
                color = when {
                    on -> scheme.onPrimary
                    enabled -> scheme.onSurface
                    else -> scheme.outline
                },
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
        }
    }
}

@Composable
private fun rememberMicSwitch(store: Store): () -> Unit {
    val context = LocalContext.current
    val ask = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        if (granted) store.mic.start() else store.report(IllegalStateException("the microphone permission was refused"))
    }
    return {
        val allowed = ContextCompat.checkSelfPermission(context, Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED
        if (allowed || store.mic.state.value != null) store.mic.toggle() else ask.launch(Manifest.permission.RECORD_AUDIO)
    }
}
