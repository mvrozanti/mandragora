package ac.mvr.phone.logic

import org.junit.Assert.assertEquals
import org.junit.Test

class MetricsTest {
    @Test
    fun `a value reads in its unit`() {
        assertEquals("0.8%", metricLabel(0.77, "percent"))
        assertEquals("110%", metricLabel(110.1, "percent"))
        assertEquals("55", metricLabel(55.0, "short"))
        assertEquals("2.5", metricLabel(2.5, "short"))
        assertEquals("13360", metricLabel(13360.4, "short"))
        assertEquals("86°C", metricLabel(86.12, "celsius"))
        assertEquals("15.4 G", metricLabel(15.36, "decgbytes"))
        assertEquals("1d 0h", metricLabel(86450.0, "s"))
        assertEquals("4.5 G", metricLabel(4.878e9, "bytes"))
        assertEquals("84 K/s", metricLabel(86_000.0, "Bps"))
    }

    @Test
    fun `smaller sizes and times keep their own units`() {
        assertEquals("2.0 T", bytesLabel(2.0 * 1024 * 1024 * 1024 * 1024))
        assertEquals("1.5 M", bytesLabel(1.5 * 1024 * 1024))
        assertEquals("12", bytesLabel(12.0))
        assertEquals("2h 5m", durationLabel(7500.0))
        assertEquals("5m", durationLabel(300.0))
        assertEquals("9s", durationLabel(9.0))
    }

    @Test
    fun `long ranges name the day`() {
        assertEquals(5, metricTimeLabel(1_797_000_000, "1h").length)
        assertEquals(11, metricTimeLabel(1_797_000_000, "7d").length)
    }
}
