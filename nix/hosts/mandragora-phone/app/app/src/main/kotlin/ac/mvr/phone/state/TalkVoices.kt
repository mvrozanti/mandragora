package ac.mvr.phone.state

import ac.mvr.phone.logic.DeskVoice
import ac.mvr.phone.logic.PHONE_VOICE
import ac.mvr.phone.logic.previewLine
import ac.mvr.phone.logic.speechFailure
import ac.mvr.phone.logic.speechChunks
import ac.mvr.phone.net.SttClient
import ac.mvr.phone.play.DeskSpeaker
import ac.mvr.phone.play.Speaker
import kotlinx.coroutines.Job
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch

// A preview is what loads the voice after a while, so it waits for that.
private const val PREVIEW_PATIENCE_MS = 60_000L

// Voice mode's voice, as the voice picker offers it: the phone's own engine or
// one of the voices the desktop speaks in.
class TalkVoices(private val store: Store, private val stt: SttClient, private val desk: DeskSpeaker, private val talking: () -> Boolean) {
    private val pickedFlow = MutableStateFlow(store.prefs.talkDesk)
    val picked: StateFlow<String> = pickedFlow
    private val offeredFlow = MutableStateFlow<List<DeskVoice>?>(null)
    val offered: StateFlow<List<DeskVoice>?> = offeredFlow
    private val previewFlow = MutableStateFlow<String?>(null)
    val previewing: StateFlow<String?> = previewFlow
    private val failedFlow = MutableStateFlow<String?>(null)
    val failed: StateFlow<String?> = failedFlow
    private var previewJob: Job? = null

    fun load() {
        store.scope.launch { offeredFlow.value = runCatching { stt.voices() }.getOrDefault(emptyList()) }
    }

    // A line is played in the voice at once, so it is chosen by ear. While
    // voice mode talks, nothing plays: its next reply is in the new voice.
    fun pick(id: String) {
        store.prefs.talkDesk = id
        pickedFlow.value = id
        failedFlow.value = null
        if (talking()) return
        stopPreview()
        previewJob = store.scope.launch {
            previewFlow.value = id
            try {
                preview(id)
            } finally {
                previewFlow.value = null
            }
        }
    }

    private suspend fun preview(id: String) {
        val line = previewLine("pt")
        val prefs = store.prefs
        if (id != PHONE_VOICE) {
            val error = desk.say(speechChunks(line), "pt", id, prefs.talkRate, PREVIEW_PATIENCE_MS).error
            if (error != null && !desk.halted) failedFlow.value = speechFailure(error.message)
            return
        }
        val phone = Speaker(store.appContext, prefs.talkEngine)
        try {
            phone.say(line, "pt", prefs.talkVoicePt, prefs.talkRate)
        } finally {
            phone.close()
        }
    }

    // Only a preview's voice: voice mode's own reply is never cut from here.
    fun stopPreview() {
        val running = previewJob ?: return
        previewJob = null
        if (!running.isActive) return
        desk.stop()
        running.cancel()
    }
}
