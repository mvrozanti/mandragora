package ac.mvr.phone.logic

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class ChartTest {
    @Test
    fun `an axis never leaves what the unit can hold`() {
        assertNull(chartRange(emptyList(), "percent"))
        assertEquals(ChartRange(0.0, 1.08), chartRange(listOf(0.0, 0.0), "short"))
        assertEquals(ChartRange(0.0, 100.0), chartRange(listOf(2.0, 99.0), "percent"))
        assertEquals(216.0, chartRange(listOf(0.0, 200.0), "percent")!!.hi, 1e-9)
        assertEquals(-10.8, chartRange(listOf(-10.0, 0.0), "celsius")!!.lo, 1e-9)
    }

    @Test
    fun `a point sits at its time, not at its place in the list`() {
        assertEquals(0.75f, chartX(175, 100, 200), 1e-6f)
        assertEquals(0.5f, chartX(100, 100, 100), 1e-6f)
    }

    @Test
    fun `a hole in the samples breaks the line`() {
        val full = listOf(0L, 60L, 120L, 180L)
        val holed = listOf(0L, 60L, 600L)
        val step = chartStep(listOf(full, holed))
        assertEquals(60L, step)
        assertEquals(listOf(0..3), chartSegments(full, step))
        assertEquals(listOf(0..1, 2..2), chartSegments(holed, step))
        assertEquals(emptyList<IntRange>(), chartSegments(emptyList(), step))
        assertEquals(0L, chartStep(listOf(listOf(5L), emptyList())))
        assertEquals(listOf(0..0), chartSegments(listOf(5L), 0L))
    }

    @Test
    fun `ten series get ten hues`() {
        val hues = (0 until 10).map { seriesHue(75f, it) }
        assertEquals(75f, hues.first(), 1e-3f)
        val sorted = hues.sorted()
        assertEquals(true, (sorted.zipWithNext { a, b -> b - a } + (sorted.first() + 360f - sorted.last())).all { it > 20f })
    }
}
