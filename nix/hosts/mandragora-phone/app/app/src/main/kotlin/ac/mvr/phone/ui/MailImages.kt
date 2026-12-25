package ac.mvr.phone.ui

import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.unit.dp
import ac.mvr.phone.net.MailImage
import ac.mvr.phone.play.Artwork
import ac.mvr.phone.state.Store

@Composable
fun MailImages(store: Store, id: String, images: List<MailImage>) {
    Column(
        modifier = Modifier.fillMaxWidth().padding(top = 10.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        images.forEach { image -> MailImageItem(store, id, image) }
    }
}

@Composable
private fun MailImageItem(store: Store, id: String, image: MailImage) {
    val scheme = MaterialTheme.colorScheme
    var bitmap by remember(id, image.part) { mutableStateOf<ImageBitmap?>(null) }
    var failed by remember(id, image.part) { mutableStateOf(false) }

    LaunchedEffect(id, image.part) {
        val bytes = runCatching { store.bridge.mailImage(id, image.part) }.getOrNull()
        bitmap = bytes?.let { Artwork.decode(it, 1600)?.asImageBitmap() }
        failed = bytes != null && bitmap == null
    }

    val shown = bitmap
    when {
        shown != null -> Image(
            shown,
            contentDescription = image.name.ifBlank { image.cid.ifBlank { "image" } },
            contentScale = ContentScale.FillWidth,
            modifier = Modifier
                .fillMaxWidth()
                .clip(RoundedCornerShape(12.dp))
                .aspectRatio(shown.width.toFloat() / shown.height),
        )
        failed -> Text("image did not open", style = MaterialTheme.typography.bodySmall, color = scheme.outline)
        else -> Box(modifier = Modifier.fillMaxWidth().height(160.dp).clip(RoundedCornerShape(12.dp)).background(scheme.surfaceContainerLow))
    }
    if (image.disposition == "attachment" && image.name.isNotBlank()) {
        Text(image.name, style = MaterialTheme.typography.labelMedium, color = scheme.onSurfaceVariant)
    }
}
