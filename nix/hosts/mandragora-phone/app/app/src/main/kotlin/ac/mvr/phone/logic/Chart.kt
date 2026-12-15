package ac.mvr.phone.logic

private const val PAD = 0.08
private const val FLAT = 1e-9
private const val GAP_STEPS = 2.5
private const val GOLDEN_ANGLE = 137.508f

data class ChartRange(val lo: Double, val hi: Double)

fun chartRange(values: List<Double>, unit: String): ChartRange? {
    if (values.isEmpty()) return null
    val min = values.min()
    val max = values.max()
    val span = if (max - min < FLAT) 1.0 else max - min
    val lo = min - span * PAD
    val hi = min + span + span * PAD
    return ChartRange(
        lo = if (min >= 0) lo.coerceAtLeast(0.0) else lo,
        hi = if (unit == "percent" && max <= 100) hi.coerceAtMost(100.0) else hi,
    )
}

fun chartStep(times: List<List<Long>>): Long =
    times.flatMap { it.zipWithNext { a, b -> b - a } }.filter { it > 0 }.minOrNull() ?: 0L

// a program that stopped reporting leaves a hole, not a straight line to the next time it ran
fun chartSegments(times: List<Long>, step: Long): List<IntRange> {
    val segments = mutableListOf<IntRange>()
    var start = 0
    for (i in times.indices) {
        val ends = i == times.lastIndex || (step > 0 && times[i + 1] - times[i] > step * GAP_STEPS)
        if (ends) {
            segments += start..i
            start = i + 1
        }
    }
    return segments
}

fun chartX(ts: Long, first: Long, last: Long): Float =
    if (last <= first) 0.5f else (ts - first).toFloat() / (last - first)

fun seriesHue(base: Float, index: Int): Float = (base + index * GOLDEN_ANGLE) % 360f
