package ac.mvr.phone.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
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
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.core.graphics.ColorUtils
import ac.mvr.phone.logic.ChartRange
import ac.mvr.phone.logic.chartRange
import ac.mvr.phone.logic.chartSegments
import ac.mvr.phone.logic.chartStep
import ac.mvr.phone.logic.chartX
import ac.mvr.phone.logic.metricLabel
import ac.mvr.phone.logic.metricTimeLabel
import ac.mvr.phone.logic.seriesHue
import ac.mvr.phone.net.MetricSeries

private data class ChartScale(val range: ChartRange, val step: Long, val first: Long, val last: Long) {
    fun x(ts: Long, width: Float): Float = chartX(ts, first, last) * width
    fun y(value: Double, height: Float): Float = height - ((value - range.lo) / (range.hi - range.lo) * height).toFloat()
}

private fun chartScale(series: List<MetricSeries>, unit: String): ChartScale? {
    val range = chartRange(series.flatMap { s -> (0 until s.size).map { s.value(it) } }, unit) ?: return null
    val times = series.map { it.times() }
    return ChartScale(range, chartStep(times), times.mapNotNull { it.firstOrNull() }.min(), times.mapNotNull { it.lastOrNull() }.max())
}

private fun segmentPath(s: MetricSeries, segment: IntRange, scale: ChartScale, size: Size): Path {
    val path = Path()
    for (i in segment) {
        val x = scale.x(s.ts(i), size.width)
        val y = scale.y(s.value(i), size.height)
        if (i == segment.first) path.moveTo(x, y) else path.lineTo(x, y)
    }
    return path
}

private fun DrawScope.drawChartSeries(s: MetricSeries, color: Color, filled: Boolean, scale: ChartScale) {
    val stroke = 1.5f.dp.toPx()
    for (segment in chartSegments(s.times(), scale.step)) {
        val from = scale.x(s.ts(segment.first), size.width)
        if (segment.first == segment.last) {
            drawCircle(color, stroke, Offset(from, scale.y(s.value(segment.first), size.height)))
            continue
        }
        val path = segmentPath(s, segment, scale, size)
        drawPath(path, color, style = Stroke(width = stroke, cap = StrokeCap.Round, join = StrokeJoin.Round))
        if (filled) {
            path.lineTo(scale.x(s.ts(segment.last), size.width), size.height)
            path.lineTo(from, size.height)
            path.close()
            drawPath(path, color.copy(alpha = 0.12f))
        }
    }
}

@Composable
private fun seriesPalette(count: Int): List<Color> {
    val primary = MaterialTheme.colorScheme.primary
    val hsl = FloatArray(3)
    ColorUtils.colorToHSL(primary.toArgb(), hsl)
    return List(count.coerceAtLeast(1)) { index ->
        if (index == 0) primary else Color.hsl(seriesHue(hsl[0], index), hsl[1].coerceAtLeast(0.45f), hsl[2].coerceIn(0.6f, 0.75f))
    }
}

@Composable
private fun ChartCanvas(series: List<MetricSeries>, unit: String, scale: ChartScale, palette: List<Color>, compact: Boolean, range: String) {
    if (!compact) AxisLabel(metricLabel(scale.range.hi, unit))
    Canvas(Modifier.fillMaxWidth().height(if (compact) 72.dp else 120.dp)) {
        series.forEachIndexed { index, s -> drawChartSeries(s, palette[index], index == 0, scale) }
    }
    if (compact) return
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
        AxisLabel(metricLabel(scale.range.lo, unit))
        AxisLabel("${metricTimeLabel(scale.first, range)} – ${metricTimeLabel(scale.last, range)}")
    }
}

@Composable
private fun AxisLabel(text: String) {
    Text(text, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.outline, maxLines = 1)
}

@Composable
private fun ChartLegend(series: List<MetricSeries>, palette: List<Color>) {
    val scheme = MaterialTheme.colorScheme
    Column(Modifier.padding(top = 4.dp), verticalArrangement = Arrangement.spacedBy(2.dp)) {
        series.forEachIndexed { index, s ->
            if (s.label.isNotEmpty()) {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    Box(Modifier.size(8.dp).clip(CircleShape).background(palette[index]))
                    Text(s.label, style = MaterialTheme.typography.labelSmall, color = scheme.onSurfaceVariant, maxLines = 1, overflow = TextOverflow.Ellipsis)
                }
            }
        }
    }
}

@Composable
fun LineChart(series: List<MetricSeries>, unit: String, modifier: Modifier = Modifier, compact: Boolean = false, range: String = "6h") {
    val scale = chartScale(series, unit)
    if (scale == null) {
        Box(modifier.height(96.dp)) { Label("no data yet") }
        return
    }
    val palette = seriesPalette(series.size)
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
    val palette = seriesPalette(series.size)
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
                            .background(palette[index]),
                    )
                }
                Text(
                    metricLabel(value, unit),
                    style = MaterialTheme.typography.labelMedium,
                    color = scheme.onSurface,
                    modifier = Modifier.width(72.dp),
                    textAlign = TextAlign.End,
                    maxLines = 1,
                )
            }
        }
    }
}
