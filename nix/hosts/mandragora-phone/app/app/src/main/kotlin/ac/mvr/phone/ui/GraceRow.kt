package ac.mvr.phone.ui

import ac.mvr.phone.logic.GRACE_MS
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.delay

@Composable
internal fun GraceRow(title: String, doing: String, detail: String?, until: Long, onUndo: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    var left by remember(until) { mutableLongStateOf(until - System.currentTimeMillis()) }
    LaunchedEffect(until) {
        while (left > 0) {
            delay(50)
            left = until - System.currentTimeMillis()
        }
    }
    val share = (left.toFloat() / GRACE_MS).coerceIn(0f, 1f)
    val seconds = ((left + 999) / 1000).coerceAtLeast(0)
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(12.dp))
            .background(scheme.errorContainer)
            .padding(start = 12.dp, end = 6.dp, top = 8.dp, bottom = 8.dp),
        horizontalArrangement = Arrangement.spacedBy(10.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Column(modifier = Modifier.weight(1f)) {
            Text(title, style = MaterialTheme.typography.bodyLarge, color = scheme.onErrorContainer)
            Label(
                if (seconds > 0) listOfNotNull("$doing in $seconds s", detail).joinToString(" · ") else "$doing…",
                color = scheme.onErrorContainer.copy(alpha = 0.8f),
            )
            Box(
                modifier = Modifier
                    .padding(top = 6.dp)
                    .fillMaxWidth()
                    .height(2.dp)
                    .clip(CircleShape)
                    .background(scheme.onErrorContainer.copy(alpha = 0.2f)),
            ) {
                Box(modifier = Modifier.fillMaxWidth(share).fillMaxHeight().background(scheme.onErrorContainer))
            }
        }
        if (left > 0) Chip("undo", scheme.onErrorContainer, scheme.errorContainer, onTap = onUndo)
    }
}
