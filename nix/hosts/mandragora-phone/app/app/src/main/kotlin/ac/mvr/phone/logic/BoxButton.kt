package ac.mvr.phone.logic

enum class DictationPhase { IDLE, HEARING, KEPT }

enum class BoxButton { DONE, WAIT, RETRY, NONE, MIC, STOP, SEND }

// The round button at the right of the message box. Words in the box always
// get "send": nothing being said, transcribed or answered takes it away.
fun boxButton(recording: Boolean, empty: Boolean, dictating: DictationPhase, talking: Boolean, busy: Boolean): BoxButton = when {
    recording -> BoxButton.DONE
    !empty -> BoxButton.SEND
    dictating == DictationPhase.HEARING -> BoxButton.WAIT
    dictating == DictationPhase.KEPT -> BoxButton.RETRY
    // Voice mode's own bar, just above, has the microphone and the stop.
    talking -> BoxButton.NONE
    busy -> BoxButton.STOP
    else -> BoxButton.MIC
}
