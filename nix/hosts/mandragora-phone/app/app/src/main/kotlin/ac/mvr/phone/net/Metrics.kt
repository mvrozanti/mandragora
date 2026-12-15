package ac.mvr.phone.net

import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.double
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.long

@Serializable
data class MetricSeries(
    val label: String = "",
    val points: List<JsonArray> = emptyList(),
) {
    val size: Int get() = points.size
    fun ts(index: Int): Long = points[index][0].jsonPrimitive.long
    fun value(index: Int): Double = points[index][1].jsonPrimitive.double
    fun times(): List<Long> = points.indices.map { ts(it) }
    fun last(): Double? = if (points.isEmpty()) null else value(points.size - 1)
}

@Serializable
data class MetricPanel(
    val key: String = "",
    val kind: String = "chart",
    val title: String = "",
    val unit: String = "short",
    val series: List<MetricSeries> = emptyList(),
)

@Serializable
data class MetricsFeed(
    val ts: Double = 0.0,
    val range: String = "6h",
    val options: List<String> = emptyList(),
    val panels: List<MetricPanel> = emptyList(),
)

fun parseMetricsFeed(text: String): MetricsFeed = json.decodeFromString(MetricsFeed.serializer(), text)
