package ac.mvr.phone.ui

import ac.mvr.phone.logic.ZOOM_MAX
import android.content.Context
import android.graphics.Bitmap
import android.graphics.Color as AndroidColor
import android.graphics.pdf.PdfRenderer
import android.net.Uri
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.calculateCentroid
import androidx.compose.foundation.gestures.calculateZoom
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.input.pointer.PointerEventPass
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import java.io.IOException

private const val PAGE_MAX_PX = 2600
private const val ZOOM_SETTLE_MS = 180L

// Android's renderer opens one page at a time and must not close while drawing.
private class Pages(private val renderer: PdfRenderer) {
    private val lock = Mutex()
    private var closed = false
    val count = renderer.pageCount

    suspend fun draw(index: Int, width: Int): Bitmap? = withContext(Dispatchers.IO) {
        lock.withLock {
            if (closed) return@withLock null
            renderer.openPage(index).use { page ->
                val wide = width.coerceIn(1, PAGE_MAX_PX)
                val high = (wide.toLong() * page.height / page.width).toInt().coerceIn(1, PAGE_MAX_PX * 3)
                Bitmap.createBitmap(wide, high, Bitmap.Config.ARGB_8888).also {
                    it.eraseColor(AndroidColor.WHITE)
                    page.render(it, null, null, PdfRenderer.Page.RENDER_MODE_FOR_DISPLAY)
                }
            }
        }
    }

    suspend fun close() = withContext(Dispatchers.IO) {
        lock.withLock {
            closed = true
            renderer.close()
        }
    }
}

private fun openPages(context: Context, uri: Uri): Pages {
    val file = context.contentResolver.openFileDescriptor(uri, "r") ?: throw IOException("no file")
    return runCatching { Pages(PdfRenderer(file)) }.onFailure { file.close() }.getOrThrow()
}

@Composable
fun PagesBody(uri: Uri, onFail: (String) -> Unit) {
    val context = LocalContext.current
    var pages by remember { mutableStateOf<Pages?>(null) }
    LaunchedEffect(uri) {
        val opened = withContext(Dispatchers.IO) { runCatching { openPages(context, uri) } }
        opened.onSuccess { pages = it }.onFailure { onFail(if (it is SecurityException) "this PDF asks for a password" else "this PDF could not be read") }
    }
    val ready = pages
    if (ready == null) CircularProgressIndicator() else PageList(ready, onFail)
}

@Composable
private fun PageList(pages: Pages, onFail: (String) -> Unit) {
    var scale by remember { mutableFloatStateOf(1f) }
    val sideways = rememberScrollState()
    val list = rememberLazyListState()
    val at by remember { derivedStateOf { list.firstVisibleItemIndex + 1 } }
    DisposableEffect(pages) {
        // Not the composition's own scope: that one is already cancelled here.
        onDispose { CoroutineScope(Dispatchers.IO).launch { pages.close() } }
    }
    BoxWithConstraints(
        modifier = Modifier.fillMaxSize().pointerInput(Unit) {
            // Two fingers zoom; one finger is left to the list.
            awaitEachGesture {
                awaitFirstDown(requireUnconsumed = false, pass = PointerEventPass.Initial)
                do {
                    val event = awaitPointerEvent(PointerEventPass.Initial)
                    if (event.changes.count { it.pressed } > 1) {
                        val before = scale
                        scale = (scale * event.calculateZoom()).coerceIn(1f, ZOOM_MAX)
                        val grown = scale / before - 1f
                        val under = event.calculateCentroid()
                        // Keeps what is between the fingers where it is while the page grows around it.
                        if (under != Offset.Unspecified) {
                            sideways.dispatchRawDelta((sideways.value + under.x) * grown)
                            list.dispatchRawDelta((list.firstVisibleItemScrollOffset + under.y) * grown)
                        }
                        event.changes.forEach { it.consume() }
                    }
                } while (event.changes.any { it.pressed })
            }
        },
    ) {
        val width = maxWidth * scale
        val viewport = constraints.maxWidth
        Box(modifier = Modifier.fillMaxSize().horizontalScroll(sideways)) {
            LazyColumn(state = list, modifier = Modifier.width(width).fillMaxHeight(), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                items(pages.count) { n -> PageImage(pages, n, viewport, scale, onFail) }
            }
        }
        if (pages.count > 1) {
            val tone = MaterialTheme.colorScheme.surfaceContainerHigh
            Label("$at / ${pages.count}", modifier = Modifier.align(Alignment.BottomCenter).padding(8.dp).background(tone).padding(horizontal = 8.dp, vertical = 4.dp))
        }
    }
}

@Composable
private fun PageImage(pages: Pages, index: Int, viewport: Int, scale: Float, onFail: (String) -> Unit) {
    var drawn by remember(index) { mutableStateOf<Bitmap?>(null) }
    LaunchedEffect(index, viewport, scale) {
        if (drawn != null) delay(ZOOM_SETTLE_MS)
        runCatching { pages.draw(index, (viewport * scale).toInt()) }
            .onSuccess { if (it != null) drawn = it }
            .onFailure { if (it is CancellationException) throw it else if (index == 0) onFail("this PDF could not be drawn") }
    }
    val page = drawn
    if (page == null) Box(modifier = Modifier.fillMaxWidth().aspectRatio(0.707f).background(Color.White))
    else Image(page.asImageBitmap(), "page ${index + 1}", contentScale = ContentScale.FillWidth, modifier = Modifier.fillMaxWidth().aspectRatio(page.width.toFloat() / page.height))
}
