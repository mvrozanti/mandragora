package ac.mvr.phone.ui

import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import ac.mvr.phone.logic.mailFileKey
import ac.mvr.phone.net.MailFile
import ac.mvr.phone.net.MailMessageDetail
import ac.mvr.phone.play.Artwork
import ac.mvr.phone.state.Store
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

private const val PICTURE_PX = 1600

// The pictures, then the other files. A tap opens one, holding it says what else can be done.
@Composable
fun MailMedia(store: Store, message: MailMessageDetail) {
    if (message.images.isEmpty() && message.files.isEmpty()) return
    Column(
        modifier = Modifier.fillMaxWidth().padding(top = 10.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        message.images.forEach { image -> key(message.id, image.part) { MailPicture(store, message.id, image) } }
        message.files.forEach { file -> key(message.id, file.part) { MailFileRow(store, message.id, file) } }
    }
}

@Composable
private fun MailHeld(store: Store, id: String, file: MailFile, picture: Boolean, content: @Composable () -> Unit) {
    val files = store.mail.files
    val actions = listOfNotNull(
        "save to the phone" to { files.save(id, file) },
        "share" to { files.share(id, file) },
        if (picture) "copy picture" to { files.copy(id, file) } else null,
        "open with another app" to { files.openElsewhere(id, file) },
    )
    Held(actions, onTap = { files.open(id, file) }, content = content)
}

@Composable
private fun MailPicture(store: Store, id: String, image: MailFile) {
    val scheme = MaterialTheme.colorScheme
    var bitmap by remember { mutableStateOf<ImageBitmap?>(null) }
    var failed by remember { mutableStateOf(false) }

    LaunchedEffect(Unit) {
        val file = runCatching { store.mail.files.fetch(id, image) }.getOrNull()
        bitmap = file?.let { withContext(Dispatchers.IO) { runCatching { Artwork.decode(it.readBytes(), PICTURE_PX) }.getOrNull() } }?.asImageBitmap()
        failed = bitmap == null
    }

    val shown = bitmap
    when {
        shown != null -> {
            MailHeld(store, id, image, picture = true) {
                Image(
                    shown,
                    contentDescription = image.name.ifBlank { image.cid.ifBlank { "image" } },
                    contentScale = ContentScale.FillWidth,
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(12.dp))
                        .aspectRatio(shown.width.toFloat() / shown.height),
                )
            }
            Done(store, id, image, image.name.takeIf { image.disposition == "attachment" }.orEmpty())
        }
        failed -> MailFileRow(store, id, image)
        else -> Box(modifier = Modifier.fillMaxWidth().height(160.dp).clip(RoundedCornerShape(12.dp)).background(scheme.surfaceContainerLow))
    }
}

@Composable
private fun MailFileRow(store: Store, id: String, file: MailFile) {
    val scheme = MaterialTheme.colorScheme
    val name = remember(file) { store.mail.files.nameOf(file) }
    MailHeld(store, id, file, picture = false) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .heightIn(min = 56.dp)
                .clip(RoundedCornerShape(12.dp))
                .background(scheme.surfaceContainerLow)
                .padding(horizontal = 12.dp, vertical = 8.dp),
            horizontalArrangement = Arrangement.spacedBy(14.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Icon(fileIcon(name), null, tint = scheme.onSurfaceVariant, modifier = Modifier.size(24.dp))
            Text(name, style = MaterialTheme.typography.bodyLarge, maxLines = 2, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
        }
    }
    Done(store, id, file, "")
}

// The line under a file: what was just done with it, or else its [name].
@Composable
private fun Done(store: Store, id: String, file: MailFile, name: String) {
    val scheme = MaterialTheme.colorScheme
    val said by store.mail.files.said.collectAsStateWithLifecycle()
    val now = said[mailFileKey(id, file.part)]
    val text = now ?: name
    if (text.isNotBlank()) Text(text, style = MaterialTheme.typography.labelMedium, color = if (now != null) scheme.primary else scheme.onSurfaceVariant)
}
