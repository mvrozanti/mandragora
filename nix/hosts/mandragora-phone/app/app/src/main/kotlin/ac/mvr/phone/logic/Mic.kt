package ac.mvr.phone.logic

// What the desktop does with the phone's microphone, in words.
fun micLine(receiving: Boolean, listeners: List<String>): String = when {
    !receiving -> "on · no sound arriving"
    listeners.isEmpty() -> "on · nothing is recording"
    listeners.size == 1 -> "on · ${listeners[0]} is recording"
    listeners.size == 2 -> "on · ${listeners[0]} and ${listeners[1]} are recording"
    else -> "on · ${listeners.size} programs are recording"
}

// How long the desktop has been out of reach, and whether that is too long.
class Contact(private val limitMs: Long, private var lastMs: Long) {
    fun lost(nowMs: Long, answered: Boolean): Boolean {
        if (answered) lastMs = nowMs
        return nowMs - lastMs >= limitMs
    }
}
