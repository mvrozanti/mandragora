package ac.mvr.phone.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import ac.mvr.phone.logic.metricLabel
import ac.mvr.phone.logic.metricTimeLabel
import ac.mvr.phone.net.MetricSeries

@Composable
private fun seriesPalette(): List<Color> {
    val s = MaterialTheme.colorScheme
    return listOf(s.primary, s.tertiary, s.secondary, s.primaryContainer, s.secondaryContainer, s.tertiaryContainer)
}

@Composable
fun LineChart(series: List<MetricSeries>, unit: String, modifier: Modifier = Modifier, compact: Boolean = false, range: String = "6h") {
    val scheme = MaterialTheme.colorScheme
    val palette = seriesPalette()
    val values = series.flatMap { s -> (0 until s.size).map { s.value(it) } }
    if (values.isEmpty()) {
        Box(modifier.height(96.dp)) { Label("no data yet") }
        return
    }
    var lo = values.minOrNull() ?: 0.0
    var hi = values.maxOrNull() ?: 1.0
    if (hi - lo < 1e-9) hi = lo + 1.0
    val span = hi - lo
    lo -= span * 0.08
    hi += span * 0.08
    val n = series.maxOf { it.size }
    val firstTs = series.mapNotNull { s -> if (s.size > 0) s.ts(0) else null }.minOrNull()
    val lastTs = series.mapNotNull { s -> if (s.size > 0) s.ts(s.size - 1) else null }.maxOrNull()
    Column(modifier) {
        Box(Modifier.fillMaxWidth().height(if (compact) 72.dp else 120.dp)) {
            Canvas(Modifier.fillMaxSize()) {
                val w = size.width
                val h = size.height
                fun xFor(i: Int) = if (n <= 1) w / 2f else i.toFloat() / (n - 1) * w
                fun yFor(v: Double) = (h - ((v - lo) / (hi - lo) * h).toFloat()).toFloat()
                series.forEachIndexed { si, s ->
                    if (s.size >= 2) {
                        val color = palette[si % palette.size]
                        val path = Path()
                        for (i in 0 until s.size) {
                            val x = xFor(i)
                            val y = yFor(s.value(i))
                            if (i == 0) path.moveTo(x, y) else path.lineTo(x, y)
                        }
                        drawPath(path, color, style = Stroke(width = 1.5f.dp.toPx(), cap = StrokeCap.Round, join = StrokeJoin.Round))
                        if (si == 0) {
                            val area = Path().apply {
                                moveTo(xFor(0), h)
                                for (i in 0 until s.size) lineTo(xFor(i), yFor(s.value(i)))
                                lineTo(xFor(s.size - 1), h)
                                close()
                            }
                            drawPath(area, color.copy(alpha = 0.12f))
                        }
                    }
                }
            }
            if (!compact) {
                Text(metricLabel(hi, unit), style = MaterialTheme.typography.labelSmall, color = scheme.outline, modifier = Modifier.align(Alignment.TopStart).padding(4.dp))
                Text(metricLabel(lo, unit), style = MaterialTheme.typography.labelSmall, color = scheme.outline, modifier = Modifier.align(Alignment.BottomStart).padding(4.dp))
                val left = firstTs?.let { metricTimeLabel(it, range) }
                val right = lastTs?.let { metricTimeLabel(it, range) }
                if (left != null && right != null) {
                    Text("$left – $right", style = MaterialTheme.typography.labelSmall, color = scheme.outline, modifier = Modifier.align(Alignment.BottomEnd).padding(4.dp))
                }
            }
        }
        if (!compact) {
            Column(Modifier.padding(top = 4.dp), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                series.forEachIndexed { i, s ->
                    if (s.label.isNotEmpty()) {
                        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            Box(Modifier.size(8.dp).clip(CircleShape).background(palette[i % palette.size]))
                            Text(s.label, style = MaterialTheme.typography.labelSmall, color = scheme.onSurfaceVariant, maxLines = 1, overflow = TextOverflow.Ellipsis)
                        }
                    }
                }
            }
        }
    }
}

@Composable
fun StatTile(title: String, value: Double?, unit: String) {
    val scheme = MaterialTheme.colorScheme
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween, verticalAlignment = Alignment.CenterVertically) {
        Label(title)
        Text(value?.let { metricLabel(it, unit) } ?: "—", style = MaterialTheme.typography.titleLarge, color = scheme.onSurface)
    }
}

@Composable
fun BarList(series: List<MetricSeries>, unit: String) {
    val scheme = MaterialTheme.colorScheme
    val palette = seriesPalette()
    val max = series.mapNotNull { it.last() }.filter { it > 0 }.maxOrNull() ?: 1.0
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        series.forEachIndexed { i, s ->
            val v = s.last() ?: return@forEachIndexed
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Text(s.label.ifEmpty { "#${i + 1}" }, style = MaterialTheme.typography.labelSmall, color = scheme.onSurfaceVariant, modifier = Modifier.width(96.dp), maxLines = 1, overflow = TextOverflow.Ellipsis)
                Box(Modifier.weight(1f).height(8.dp).clip(RoundedCornerShape(4.dp)).background(scheme.outlineVariant)) {
                    Box(Modifier.fillMaxWidth((v / max).toFloat().coerceIn(0.02f, 1f)).fillMaxHeight().background(palette[i % palette.size]))
                }
                Text(metricLabel(v, unit), style = MaterialTheme.typography.labelMedium, color = scheme.onSurface)
            }
        }
    }
}
