package ac.mvr.phone.logic

import android.media.AudioManager

const val ALARM_KIND = "nuclear_alarm"
const val ALARM_WAIT_S = 50

private const val RETRY_MS = 2_000L
private const val RETRY_RINGING_MS = 5_000L
private const val RETRY_MAX_MS = 60_000L
private const val BETWEEN_POLLS_MS = 500L
private const val CHECK_MS = 5 * 60_000L

/** On vibrate the phone only shakes. Silent still sounds: only vibrate was asked to keep it quiet. */
fun sirenSounds(ringerMode: Int): Boolean = ringerMode != AudioManager.RINGER_MODE_VIBRATE

/**
 * The desktop passes alarms on, so the server is asked directly only while the desktop is unreachable,
 * while the siren sounds (accepting on the desktop must stop it here), and now and then in between.
 */
fun alarmFollows(ringing: Boolean, deskLive: Boolean): Boolean = ringing || !deskLive

fun alarmPauseMs(ringing: Boolean, deskLive: Boolean, misses: Int): Long = when {
    misses > 0 -> (RETRY_MS shl (misses - 1).coerceAtMost(10)).coerceAtMost(if (ringing) RETRY_RINGING_MS else RETRY_MAX_MS)
    alarmFollows(ringing, deskLive) -> BETWEEN_POLLS_MS
    else -> CHECK_MS
}

enum class AlarmMove { RING, STOP, TELL, REST }

/** What the server's answer means here. [active] is the event it is sounding, 0 for none. */
fun alarmMove(active: Long, ringing: Long, accepted: Long): AlarmMove = when {
    active == 0L -> if (ringing == 0L) AlarmMove.REST else AlarmMove.STOP
    active <= accepted -> AlarmMove.TELL
    active == ringing -> AlarmMove.REST
    else -> AlarmMove.RING
}
