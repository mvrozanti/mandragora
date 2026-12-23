package ac.mvr.phone.logic

import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.time.ZonedDateTime
import java.time.format.DateTimeFormatter
import java.util.Locale

internal fun at(epoch: Double, zone: ZoneId): ZonedDateTime = Instant.ofEpochMilli((epoch * 1000).toLong()).atZone(zone)

internal fun ZonedDateTime.say(pattern: String): String = format(DateTimeFormatter.ofPattern(pattern, Locale.ENGLISH))

fun mailDay(epoch: Double, zone: ZoneId): LocalDate = at(epoch, zone).toLocalDate()

/** Short time for a message: clock time today, weekday this week, day-month older. */
fun mailWhen(epoch: Double, today: LocalDate, zone: ZoneId): String {
    val time = at(epoch, zone)
    val day = time.toLocalDate()
    return when {
        day == today -> time.say("HH:mm")
        day.isAfter(today.minusDays(7)) -> time.say("EEE")
        else -> time.say("d MMM")
    }
}

/** When the desktop last fetched, as a clock time: a widget is drawn once and read hours later, so "2m ago" would lie. */
fun mailSynced(syncedAt: Double?, today: LocalDate, zone: ZoneId): String {
    val time = at(syncedAt ?: return "not synced since the desktop started", zone)
    return "synced " + time.say(if (time.toLocalDate() == today) "HH:mm" else "d MMM HH:mm")
}
