package ac.mvr.phone.ui

import ac.mvr.phone.logic.ViewKind
import ac.mvr.phone.logic.ZOOM_MAX
import ac.mvr.phone.logic.panLimit
import ac.mvr.phone.state.Store
import ac.mvr.phone.state.Viewed
import ac.mvr.phone.state.Viewing
import android.content.Context
import android.graphics.ImageDecoder
import android.graphics.drawable.Animatable
import android.graphics.drawable.Drawable
import android.net.Uri
import android.widget.ImageView
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.gestures.detectTransformGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.systemBarsPadding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.OpenInNew
import androidx.compose.material.icons.filled.Close
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

private const val PICTURE_MAX_PX = 4096
private const val DOUBLE_TAP_ZOOM = 2.5f

// Every file the app opens is shown here, over whatever screen it was opened from.
@Composable
fun FileViewer(store: Store) {
    val open by store.viewer.viewing.collectAsStateWithLifecycle()
    val viewing = open ?: return
    val scheme = MaterialTheme.colorScheme
    // Not a Dialog: its window is laid out taller than the screen by the height of the status bar.
    BackHandler(onBack = store.viewer::close)
    Surface(modifier = Modifier.fillMaxSize(), color = scheme.surface) {
        Column(modifier = Modifier.fillMaxSize().systemBarsPadding()) {
            Row(modifier = Modifier.fillMaxWidth().padding(start = 16.dp, end = 4.dp, top = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                Text(
                    viewing.name,
                    style = MaterialTheme.typography.titleMedium,
                    color = scheme.onSurface,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.weight(1f),
                )
                IconButton(onClick = { store.viewer.openElsewhere(viewing) }) { Icon(Icons.AutoMirrored.Filled.OpenInNew, "open with another app", tint = scheme.onSurface) }
                IconButton(onClick = store.viewer::close) { Icon(Icons.Filled.Close, "close", tint = scheme.onSurface) }
            }
            Box(modifier = Modifier.weight(1f).fillMaxWidth(), contentAlignment = Alignment.Center) {
                key(viewing) { ViewerBody(viewing) { store.viewer.openElsewhere(viewing) } }
            }
            Notice(store, Modifier.padding(horizontal = 14.dp))
        }
    }
}

@Composable
private fun ViewerBody(viewing: Viewing, onElsewhere: () -> Unit) {
    var failed by remember { mutableStateOf<String?>(null) }
    val problem = failed
    val text = viewing.said.text
    when {
        problem != null -> CannotShow(problem, onElsewhere)
        text != null -> TextBody(text)
        viewing.kind == ViewKind.IMAGE -> PictureBody(viewing.shown) { failed = it }
        viewing.kind == ViewKind.VIDEO || viewing.kind == ViewKind.AUDIO -> MediaBody(viewing.shown, video = viewing.kind == ViewKind.VIDEO) { failed = it }
        viewing.kind == ViewKind.PDF -> PagesBody(viewing.shown) { failed = it }
        else -> CannotShow(viewing.said.problem ?: "mandragora has no viewer for this kind of file", onElsewhere)
    }
}

@Composable
private fun CannotShow(why: String, onElsewhere: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    Column(modifier = Modifier.padding(horizontal = 32.dp), horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(16.dp)) {
        Text(why, style = MaterialTheme.typography.bodyMedium, color = scheme.onSurfaceVariant, textAlign = TextAlign.Center)
        ChatChip("open with another app", scheme.primary, scheme.onPrimary, onTap = onElsewhere)
    }
}

// Long lines wrap; a long press selects to copy.
@Composable
private fun TextBody(viewed: Viewed) {
    val scheme = MaterialTheme.colorScheme
    val lines = remember(viewed) { viewed.text.lines() }
    Column(modifier = Modifier.fillMaxSize()) {
        if (viewed.cut) Label("only the first 2 MB", modifier = Modifier.padding(horizontal = 16.dp))
        SelectionContainer(modifier = Modifier.weight(1f)) {
            LazyColumn(modifier = Modifier.fillMaxSize(), contentPadding = PaddingValues(horizontal = 16.dp, vertical = 8.dp)) {
                items(lines.size) { n ->
                    Text(lines[n].ifEmpty { " " }, fontFamily = FontFamily.Monospace, style = MaterialTheme.typography.bodySmall, color = scheme.onSurface)
                }
            }
        }
    }
}

private fun decodePicture(context: Context, uri: Uri): Drawable =
    ImageDecoder.decodeDrawable(ImageDecoder.createSource(context.contentResolver, uri)) { decoder, info, _ ->
        val longest = maxOf(info.size.width, info.size.height)
        if (longest > PICTURE_MAX_PX) decoder.setTargetSampleSize((longest + PICTURE_MAX_PX - 1) / PICTURE_MAX_PX)
    }

@Composable
private fun PictureBody(uri: Uri, onFail: (String) -> Unit) {
    val context = LocalContext.current
    var picture by remember { mutableStateOf<Drawable?>(null) }
    LaunchedEffect(uri) {
        withContext(Dispatchers.IO) { runCatching { decodePicture(context, uri) } }
            .onSuccess { picture = it }
            .onFailure { onFail("this picture could not be read") }
    }
    val drawable = picture
    if (drawable == null) CircularProgressIndicator() else Zoomed {
        AndroidView(
            factory = { ImageView(it).apply { scaleType = ImageView.ScaleType.FIT_CENTER } },
            update = { view ->
                view.setImageDrawable(drawable)
                (drawable as? Animatable)?.start()
            },
            modifier = Modifier.fillMaxSize(),
        )
    }
}

// Pinch, drag and double tap.
@Composable
private fun Zoomed(content: @Composable () -> Unit) {
    var scale by remember { mutableFloatStateOf(1f) }
    var offset by remember { mutableStateOf(Offset.Zero) }
    Box(
        modifier = Modifier
            .fillMaxSize()
            .clipToBounds()
            .pointerInput(Unit) {
                fun held(wanted: Offset): Offset {
                    val x = panLimit(size.width.toFloat(), scale)
                    val y = panLimit(size.height.toFloat(), scale)
                    return Offset(wanted.x.coerceIn(-x, x), wanted.y.coerceIn(-y, y))
                }
                detectTransformGestures { _, pan, zoom, _ ->
                    scale = (scale * zoom).coerceIn(1f, ZOOM_MAX)
                    offset = held(offset + pan)
                }
            }
            .pointerInput(Unit) {
                detectTapGestures(onDoubleTap = {
                    scale = if (scale > 1f) 1f else DOUBLE_TAP_ZOOM
                    offset = Offset.Zero
                })
            }
            .graphicsLayer {
                scaleX = scale
                scaleY = scale
                translationX = offset.x
                translationY = offset.y
            },
    ) { content() }
}
