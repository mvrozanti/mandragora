package ac.mvr.phone.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.unit.dp
import ac.mvr.phone.logic.metricLabel
import ac.mvr.phone.net.MetricPanel
import ac.mvr.phone.state.Store
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.collectLatest

@Composable
fun MetricsCard(store: Store, onOpen: (String) -> Unit) {
    val feed by store.metrics.state.collectAsStateWithLifecycle()
    val fresh by store.metrics.fresh.collectAsStateWithLifecycle()
    val panels = feed?.panels.orEmpty()
    val chart = panels.find { it.key == "cpu" } ?: panels.firstOrNull { it.kind == "chart" }
    HomeCard(
        key = "metrics",
        store = store,
        header = { expanded, onToggle ->
            CardHeader("metrics", when { feed == null -> null; fresh -> feed?.range; else -> "last known" }, expanded, onToggle) { onOpen("metrics") }
        },
    ) {
        when {
            feed == null -> Label("waiting for the desktop")
            chart == null || chart.series.isEmpty() -> Label("no series yet")
            else -> {
                Box(Modifier.fillMaxWidth().clip(RoundedCornerShape(10.dp)).clickable { onOpen("metrics") }) {
                    LineChart(chart.series, chart.unit, Modifier.fillMaxWidth().height(64.dp), compact = true)
                }
                val mem = panels.find { it.key == "mem-used" }
                if (mem != null) {
                    val v = mem.series.firstOrNull()?.last()
                    Label("memory " + (v?.let { metricLabel(it, mem.unit) } ?: "—"))
                }
            }
        }
    }
}

@Composable
fun MetricsScreen(store: Store, onCollapse: () -> Unit) {
    val reachable by store.reachable.collectAsStateWithLifecycle()
    val feed by store.metrics.state.collectAsStateWithLifecycle()
    val range by store.metrics.range.collectAsStateWithLifecycle()
    val options = feed?.options?.ifEmpty { listOf("1h", "6h", "24h", "7d") } ?: listOf("1h", "6h", "24h", "7d")
    LaunchedEffect(Unit) {
        store.foreground.collectLatest { foreground ->
            while (foreground) {
                runCatching { store.metrics.refresh() }
                delay(30_000)
            }
        }
    }
    Column(Modifier.fillMaxSize()) {
        ScreenHeader("metrics", reachable, onCollapse)
        Banner(reachable)
        Row(Modifier.fillMaxWidth().padding(horizontal = 14.dp), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            options.forEach { option ->
                val selected = option == range
                val scheme = MaterialTheme.colorScheme
                Box(
                    Modifier
                        .clip(RoundedCornerShape(999.dp))
                        .background(if (selected) scheme.primary else scheme.surfaceContainerHigh)
                        .clickable { store.metrics.setRange(option) }
                        .padding(horizontal = 12.dp, vertical = 6.dp),
                ) {
                    Text(option, style = MaterialTheme.typography.labelMedium, color = if (selected) scheme.onPrimary else scheme.onSurfaceVariant)
                }
            }
        }
        val panels = feed?.panels.orEmpty()
        if (feed == null) {
            Box(Modifier.weight(1f).fillMaxWidth().padding(18.dp), contentAlignment = Alignment.TopStart) { Label("waiting for the desktop") }
        } else {
            LazyColumn(
                Modifier.weight(1f).fillMaxWidth(),
                contentPadding = PaddingValues(start = 14.dp, end = 14.dp, top = 8.dp, bottom = 12.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp),
            ) {
                items(panels, key = { it.key }) { panel -> MetricPanelView(panel, feed?.range ?: range) }
            }
        }
        Notice(store, Modifier.padding(horizontal = 14.dp, vertical = 10.dp))
    }
}

@Composable
private fun MetricPanelView(panel: MetricPanel, range: String) {
    val scheme = MaterialTheme.colorScheme
    Column(
        Modifier.fillMaxWidth().clip(RoundedCornerShape(16.dp)).background(scheme.surfaceContainerLow).padding(14.dp),
        verticalArrangement = Arrangement.spacedBy(8.dp),
    ) {
        when (panel.kind) {
            "stat" -> StatTile(panel.title, panel.series.firstOrNull()?.last(), panel.unit)
            "bar" -> {
                Text(panel.title, style = MaterialTheme.typography.titleSmall, color = scheme.onSurface)
                BarList(panel.series, panel.unit)
            }
            else -> {
                Text(panel.title, style = MaterialTheme.typography.titleSmall, color = scheme.onSurface)
                LineChart(panel.series, panel.unit, range = range)
            }
        }
    }
}
