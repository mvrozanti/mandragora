package ac.mvr.phone.ui

import ac.mvr.phone.logic.fileCaption
import ac.mvr.phone.net.DeskFile
import ac.mvr.phone.state.FilesStore
import ac.mvr.phone.state.Store
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.ChevronRight
import androidx.compose.material.icons.filled.Download
import androidx.compose.material.icons.filled.Folder
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle

internal fun LazyListScope.line(key: String, text: String, isError: Boolean = false) = item(key = "line-$key") {
    val scheme = MaterialTheme.colorScheme
    Text(
        text,
        style = MaterialTheme.typography.bodyMedium,
        color = if (isError) scheme.error else scheme.outline,
        modifier = Modifier.padding(horizontal = 12.dp, vertical = 12.dp),
    )
}

internal fun LazyListScope.rows(store: Store, entries: List<DeskFile>, place: (DeskFile) -> String) =
    items(entries, key = { it.path }) { file -> FileRow(store, file, place(file)) }

@Composable
private fun FileRow(store: Store, file: DeskFile, place: String) {
    val scheme = MaterialTheme.colorScheme
    val focus = LocalFocusManager.current
    val opening by store.viewer.opening.collectAsStateWithLifecycle()
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .heightIn(min = 56.dp)
            .clip(RoundedCornerShape(12.dp))
            .clickable(enabled = !file.broken) {
                focus.clearFocus()
                if (file.dir) store.files.open(file.path) else store.viewer.openDesk(file.path)
            }
            .padding(start = 12.dp),
        horizontalArrangement = Arrangement.spacedBy(14.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Icon(if (file.dir) Icons.Filled.Folder else fileIcon(file.name), null, tint = if (file.dir) scheme.primary else scheme.onSurfaceVariant, modifier = Modifier.size(24.dp))
        Column(Modifier.weight(1f).padding(vertical = 8.dp)) {
            Text(file.name, style = MaterialTheme.typography.bodyLarge, maxLines = 2, overflow = TextOverflow.Ellipsis)
            Text(
                listOf(fileCaption(file, System.currentTimeMillis()), place).filter { it.isNotEmpty() }.joinToString(" · "),
                style = MaterialTheme.typography.bodySmall,
                color = scheme.outline,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
        }
        when {
            file.dir -> Icon(Icons.Filled.ChevronRight, null, tint = scheme.outline, modifier = Modifier.padding(end = 14.dp).size(20.dp))
            file.path in opening -> Box(Modifier.size(48.dp), contentAlignment = Alignment.Center) { Ring(opening[file.path]?.let { it / 100f }) }
            !file.broken -> SaveButton(store.files, file)
        }
    }
}

@Composable
private fun Ring(share: Float?) {
    val scheme = MaterialTheme.colorScheme
    if (share == null) CircularProgressIndicator(strokeWidth = 2.dp, color = scheme.primary, modifier = Modifier.size(20.dp))
    else CircularProgressIndicator(progress = { share }, strokeWidth = 2.dp, color = scheme.primary, trackColor = scheme.surfaceContainerHigh, modifier = Modifier.size(20.dp))
}

@Composable
private fun SaveButton(files: FilesStore, file: DeskFile) {
    val saving by files.saving.collectAsStateWithLifecycle()
    val saved by files.saved.collectAsStateWithLifecycle()
    val scheme = MaterialTheme.colorScheme
    val done = saving[file.path]
    IconButton(onClick = { files.save(file) }, enabled = done == null) {
        when {
            done != null -> Ring(done / 100f)
            file.path in saved -> Icon(Icons.Filled.Check, "saved in the phone's Download folder", tint = scheme.primary, modifier = Modifier.size(20.dp))
            else -> Icon(Icons.Filled.Download, "save to the phone", tint = scheme.outline, modifier = Modifier.size(20.dp))
        }
    }
}
