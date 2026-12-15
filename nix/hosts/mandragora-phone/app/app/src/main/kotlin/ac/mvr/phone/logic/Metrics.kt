package ac.mvr.phone.logic

import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import kotlin.math.abs
import kotlin.math.floor

private const val KIB = 1024.0
private const val MIB = KIB * 1024
private const val GIB = MIB * 1024
private const val TIB = GIB * 1024

fun metricLabel(value: Double, unit: String): String = when (unit) {
    "percent" -> (if (abs(value) < 10) "%.1f%%" else "%.0f%%").format(Locale.ROOT, value)
    "celsius" -> "%.0f°C".format(Locale.ROOT, value)
    "decgbytes" -> "%.1f G".format(Locale.ROOT, value)
    "s" -> durationLabel(value)
    "bytes" -> bytesLabel(value)
    "Bps" -> bytesLabel(value) + "/s"
    else -> (if (abs(value) >= 100 || value == floor(value)) "%.0f" else "%.1f").format(Locale.ROOT, value)
}

fun bytesLabel(value: Double): String {
    val a = abs(value)
    return when {
        a >= TIB -> "%.1f T".format(Locale.ROOT, value / TIB)
        a >= GIB -> "%.1f G".format(Locale.ROOT, value / GIB)
        a >= MIB -> "%.1f M".format(Locale.ROOT, value / MIB)
        a >= KIB -> "%.0f K".format(Locale.ROOT, value / KIB)
        else -> "%.0f".format(Locale.ROOT, value)
    }
}

fun durationLabel(seconds: Double): String {
    val s = seconds.toLong()
    val days = s / 86400
    val hours = s % 86400 / 3600
    val mins = s % 3600 / 60
    return when {
        days > 0 -> "%dd %dh".format(Locale.ROOT, days, hours)
        hours > 0 -> "%dh %dm".format(Locale.ROOT, hours, mins)
        mins > 0 -> "%dm".format(Locale.ROOT, mins)
        else -> "%ds".format(Locale.ROOT, s)
    }
}

fun metricTimeLabel(tsSeconds: Long, range: String): String {
    val format = if (range == "24h" || range == "7d") "MM-dd HH:mm" else "HH:mm"
    return SimpleDateFormat(format, Locale.ROOT).format(Date(tsSeconds * 1000))
}
