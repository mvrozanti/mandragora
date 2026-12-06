package ac.mvr.phone.logic

import ac.mvr.phone.net.Balance
import ac.mvr.phone.net.DeepseekUsage
import ac.mvr.phone.net.UsageLimit
import java.time.Instant
import java.time.ZoneId
import java.time.format.TextStyle
import java.util.Locale
import kotlin.math.ceil

private const val MINUTE_MS = 60_000L
private const val HOUR_MS = 60 * MINUTE_MS
private const val DAY_MS = 24 * HOUR_MS

private const val CRITICAL_PERCENT = 90

fun usageShare(limit: UsageLimit): Float = (limit.percent / 100).toFloat().coerceIn(0f, 1f)

fun usageCritical(limit: UsageLimit): Boolean = ceil(limit.percent).toInt() >= CRITICAL_PERCENT

private fun timeLeft(left: Long): String = when {
    left < HOUR_MS -> "${(left + MINUTE_MS - 1) / MINUTE_MS} min"
    left < DAY_MS -> "${left / HOUR_MS} h ${(left % HOUR_MS) / MINUTE_MS} min"
    else -> "${left / DAY_MS} d" + ((left % DAY_MS) / HOUR_MS).let { if (it > 0) " $it h" else "" }
}

private fun clockTime(resetsAt: Long, now: Long, zone: ZoneId): String {
    val at = Instant.ofEpochMilli(resetsAt).atZone(zone)
    val day = if (at.toLocalDate() == Instant.ofEpochMilli(now).atZone(zone).toLocalDate()) "today"
    else at.dayOfWeek.getDisplayName(TextStyle.SHORT, Locale.ENGLISH).lowercase(Locale.ROOT)
    return "%s %02d:%02d".format(Locale.ROOT, day, at.hour, at.minute)
}

fun resetLabel(resetsAt: Long?, now: Long, zone: ZoneId, exact: Boolean = false): String? = when {
    resetsAt == null -> null
    resetsAt <= now -> "resetting"
    exact -> clockTime(resetsAt, now, zone)
    else -> timeLeft(resetsAt - now)
}

fun usageValue(limit: UsageLimit, now: Long, zone: ZoneId, exact: Boolean = false): String {
    val percent = "${ceil(limit.percent).toInt()}%"
    return resetLabel(limit.resetsAt, now, zone, exact)?.let { "$percent · $it" } ?: percent
}

fun balanceLabel(balances: List<Balance>): String? =
    if (balances.isEmpty()) null
    else balances.joinToString(" + ") {
        when (it.currency.uppercase(Locale.ROOT)) {
            "USD" -> "$" + it.total
            "CNY" -> "¥" + it.total
            else -> "${it.total} ${it.currency}".trim()
        }
    }

fun deepseekValue(usage: DeepseekUsage): String {
    val balance = balanceLabel(usage.balances) ?: return usage.error ?: "no balance"
    return if (usage.available) balance else "$balance · too low to run"
}

fun staleLabel(error: String?, at: Long?, zone: ZoneId): String? = when {
    error == null -> null
    at == null -> error
    else -> Instant.ofEpochMilli(at).atZone(zone).let { "%s · last known %02d:%02d".format(Locale.ROOT, error, it.hour, it.minute) }
}
