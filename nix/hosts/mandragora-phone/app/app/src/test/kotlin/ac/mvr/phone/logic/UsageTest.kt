package ac.mvr.phone.logic

import ac.mvr.phone.net.Balance
import ac.mvr.phone.net.DeepseekUsage
import ac.mvr.phone.net.UsageLimit
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test
import java.time.ZoneId
import java.time.ZonedDateTime

class UsageTest {
    private val zone = ZoneId.of("America/Sao_Paulo")
    private val now = ZonedDateTime.of(2026, 12, 6, 16, 11, 0, 0, zone).toInstant().toEpochMilli()
    private val minute = 60_000L

    private val saturday = ZonedDateTime.of(2026, 12, 12, 16, 59, 0, 0, zone).toInstant().toEpochMilli()

    @Test
    fun aLimitReadsAsItsPercentAndTheTimeLeft() {
        assertEquals("66% · 2 h 58 min", usageValue(UsageLimit("session", 65.2, now + 178 * minute), now, zone))
        assertEquals("35% · 6 d", usageValue(UsageLimit("week", 34.7, saturday), now, zone))
        assertEquals("35% · 5 d 23 h", usageValue(UsageLimit("week", 34.7, saturday - 60 * minute), now, zone))
        assertEquals("100% · 1 min", usageValue(UsageLimit("session", 100.0, now + 5_000), now, zone))
        assertEquals("0% · resetting", usageValue(UsageLimit("session", 0.0, now - 1), now, zone))
        assertEquals("12%", usageValue(UsageLimit("week · opus", 12.0), now, zone))
        assertNull(resetLabel(null, now, zone))
    }

    @Test
    fun exactReadsAsTheClockTimeOfTheReset() {
        assertEquals("66% · today 19:09", usageValue(UsageLimit("session", 65.2, now + 178 * minute), now, zone, exact = true))
        assertEquals("66% · mon 00:09", usageValue(UsageLimit("session", 65.2, now + 478 * minute), now, zone, exact = true))
        assertEquals("35% · sat 16:59", usageValue(UsageLimit("week", 34.7, saturday), now, zone, exact = true))
        assertEquals("0% · resetting", usageValue(UsageLimit("session", 0.0, now - 1), now, zone, exact = true))
        assertNull(resetLabel(null, now, zone, exact = true))
    }

    @Test
    fun theShareStaysInsideTheBar() {
        assertEquals(0.652f, usageShare(UsageLimit("session", 65.2)), 0.0001f)
        assertEquals(1f, usageShare(UsageLimit("session", 130.0)))
        assertEquals(0f, usageShare(UsageLimit("session", -3.0)))
    }

    @Test
    fun aLimitTurnsCriticalWhenItReads90() {
        assertEquals(true, usageCritical(UsageLimit("session", 89.2)))
        assertEquals(true, usageCritical(UsageLimit("session", 100.0)))
        assertEquals(false, usageCritical(UsageLimit("session", 89.0)))
    }

    @Test
    fun theBalanceReadsInItsOwnCurrency() {
        assertEquals("$58.51", balanceLabel(listOf(Balance("USD", "58.51"))))
        assertEquals("¥10.00 + 3.20 EUR", balanceLabel(listOf(Balance("CNY", "10.00"), Balance("EUR", "3.20"))))
        assertNull(balanceLabel(emptyList()))
        assertEquals("$58.51", deepseekValue(DeepseekUsage(balances = listOf(Balance("USD", "58.51")))))
        assertEquals("$0.00 · too low to run", deepseekValue(DeepseekUsage(available = false, balances = listOf(Balance("USD", "0.00")))))
        assertEquals("the key was refused", deepseekValue(DeepseekUsage(error = "the key was refused")))
        assertEquals("no balance", deepseekValue(DeepseekUsage()))
    }

    @Test
    fun aFailureSaysWhenTheNumbersWereLastTrue() {
        assertNull(staleLabel(null, now, zone))
        assertEquals("not signed in on the desktop", staleLabel("not signed in on the desktop", null, zone))
        assertEquals("Anthropic asked to slow down · last known 16:11", staleLabel("Anthropic asked to slow down", now, zone))
    }
}
