package ac.mvr.phone.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxScope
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
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import ac.mvr.phone.logic.metricLabel
import ac.mvr.phone.logic.metricTimeLabel
import ac.mvr.phone.net.MetricSeries

private data class ChartScale(val lo: Double, val hi: Double, val n: Int, val firstTs: Long?, val lastTs: Long?)

private fun chartScale(series: List<MetricSeries>): ChartScale? {
    val values = series.flatMap { s -> (0 until s.size).map { s.value(it) } }
    if (values.isEmpty()) return null
    var lo = values.minOrNull() ?: 0.0
    var hi = values.maxOrNull() ?: 1.0
    if (hi - lo < 1e-9) hi = lo + 1.0
    val span = hi - lo
    return ChartScale(
        lo = lo - span * 0.08,
        hi = hi + span * 0.08,
        n = series.maxOf { it.size },
        firstTs = series.mapNotNull { s -> if (s.size > 0) s.ts(0) else null }.minOrNull(),
        lastTs = series.mapNotNull { s -> if (s.size > 0) s.ts(s.size - 1) else null }.maxOrNull(),
    )
}

private fun xAt(index: Int, count: Int, width: Float): Float =
    if (count <= 1) width / 2f else index.toFloat() / (count - 1) * width

private fun yAt(value: Double, scale: ChartScale, height: Float): Float =
    (height - ((value - scale.lo) / (scale.hi - scale.lo) * height).toFloat()).toFloat()

private fun linePath(s: MetricSeries, scale: ChartScale, width: Float, height: Float): Path {
    val path = Path()
    for (i in 0 until s.size) {
        val x = xAt(i, scale.n, width)
        val y = yAt(s.value(i), scale, height)
        if (i == 0) path.moveTo(x, y) else path.lineTo(x, y)
    }
    return path
}

private fun areaPath(s: MetricSeries, scale: ChartScale, width: Float, height: Float): Path {
    val path = Path()
    path.moveTo(xAt(0, scale.n, width), height)
    for (i in 0 until s.size) path.lineTo(xAt(i, scale.n, width), yAt(s.value(i), scale, height))
    path.lineTo(xAt(s.size - 1, scale.n, width), height)
    path.close()
    return path
}

private fun DrawScope.drawChartSeries(s: MetricSeries, index: Int, scale: ChartScale, palette: List<Color>) {
    if (s.size < 2) return
    val color = palette[index % palette.size]
    val width = size.width
    val height = size.height
    drawPath(linePath(s, scale, width, height), color, style = Stroke(width = 1.5f.dp.toPx(), cap = StrokeCap.Round, join = StrokeJoin.Round))
    if (index != 0) return
    drawPath(areaPath(s, scale, width, height), color.copy(alpha = 0.12f))
}

private fun DrawScope.drawChart(series: List<MetricSeries>, scale: ChartScale, palette: List<Color>) {
    series.forEachIndexed { index, s -> drawChartSeries(s, index, scale, palette) }
}

@Composable
private fun seriesPalette(): List<Color> {
    val s = MaterialTheme.colorScheme
    return listOf(s.primary, s.tertiary, s.secondary, s.primaryContainer, s.secondaryContainer, s.tertiaryContainer)
}

@Composable
private fun BoxScope.AxisLabels(unit: String, scale: ChartScale, range: String) {
    val scheme = MaterialTheme.colorScheme
    Text(metricLabel(scale.hi, unit), style = MaterialTheme.typography.labelSmall, color = scheme.outline, modifier = Modifier.align(Alignment.TopStart).padding(4.dp))
    Text(metricLabel(scale.lo, unit), style = MaterialTheme.typography.labelSmall, color = scheme.outline, modifier = Modifier.align(Alignment.BottomStart).padding(4.dp))
    val left = scale.firstTs?.let { metricTimeLabel(it, range) }
    val right = scale.lastTs?.let { metricTimeLabel(it, range) }
    if (left != null && right != null) {
        Text("$left – $right", style = MaterialTheme.typography.labelSmall, color = scheme.outline, modifier = Modifier.align(Alignment.BottomEnd).padding(4.dp))
    }
}

@Composable
private fun ChartCanvas(series: List<MetricSeries>, unit: String, scale: ChartScale, palette: List<Color>, compact: Boolean, range: String) {
    Box(Modifier.fillMaxWidth().height(if (compact) 72.dp else 120.dp)) {
        Canvas(Modifier.fillMaxSize()) { drawChart(series, scale, palette) }
        if (!compact) AxisLabels(unit, scale, range)
    }
}

@Composable
private fun ChartLegend(series: List<MetricSeries>, palette: List<Color>) {
    val scheme = MaterialTheme.colorScheme
    Column(Modifier.padding(top = 4.dp), verticalArrangement = Arrangement.spacedBy(2.dp)) {
        series.forEachIndexed { index, s ->
            if (s.label.isNotEmpty()) {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    Box(Modifier.size(8.dp).clip(CircleShape).background(palette[index % palette.size]))
                    Text(s.label, style = MaterialTheme.typography.labelSmall, color = scheme.onSurfaceVariant, maxLines = 1, overflow = TextOverflow.Ellipsis)
                }
            }
        }
    }
}

@Composable
fun LineChart(series: List<MetricSeries>, unit: String, modifier: Modifier = Modifier, compact: Boolean = false, range: String = "6h") {
    val scale = chartScale(series)
    if (scale == null) {
        Box(modifier.height(96.dp)) { Label("no data yet") }
        return
    }
    val palette = seriesPalette()
    Column(modifier) {
        ChartCanvas(series, unit, scale, palette, compact, range)
        if (!compact) ChartLegend(series, palette)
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
        series.forEachIndexed { index, s ->
            val value = s.last() ?: return@forEachIndexed
            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Text(
                    s.label.ifEmpty { "#${index + 1}" },
                    style = MaterialTheme.typography.labelSmall,
                    color = scheme.onSurfaceVariant,
                    modifier = Modifier.width(96.dp),
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
                Box(Modifier.weight(1f).height(8.dp).clip(RoundedCornerShape(4.dp)).background(scheme.outlineVariant)) {
                    Box(
                        Modifier
                            .fillMaxWidth((value / max).toFloat().coerceIn(0.02f, 1f))
                            .fillMaxHeight()
                            .background(palette[index % palette.size]),
                    )
                }
                Text(metricLabel(value, unit), style = MaterialTheme.typography.labelMedium, color = scheme.onSurface)
            }
        }
    }
}
