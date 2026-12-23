package ac.mvr.phone.ui

import ac.mvr.phone.logic.DeskVoice
import ac.mvr.phone.logic.PHONE_VOICE
import ac.mvr.phone.logic.TALK_RATES
import ac.mvr.phone.logic.VoiceOption
import ac.mvr.phone.logic.previewLine
import ac.mvr.phone.logic.rateLabel
import ac.mvr.phone.logic.voiceDetail
import ac.mvr.phone.logic.voicesFor
import ac.mvr.phone.play.Speaker
import ac.mvr.phone.state.Store
import ac.mvr.phone.state.TalkVoices
import android.content.Context
import android.content.Intent
import androidx.compose.ui.platform.LocalContext
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.rememberScrollState
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import kotlinx.coroutines.launch

private fun LazyListScope.voiceChoices(
    title: String,
    found: List<VoiceOption>?,
    chosen: String,
    onMore: () -> Unit,
    onPick: (String) -> Unit,
) {
    item(key = "h$title") { Label(title, modifier = Modifier.padding(top = 10.dp)) }
    if (found == null) {
        item(key = "w$title") { Label("asking the phone for its voices") }
        return
    }
    val mixed = found.map { it.tag.lowercase() }.distinct().size > 1
    val usesDefault = found.none { it.name == chosen }
    item(key = "d$title") { ChoiceRow("default", "the engine's own pick", if (usesDefault) Lead.PICKED else Lead.UNPICKED, false) { onPick("") } }
    itemsIndexed(found, key = { _, voice -> title + voice.name }) { n, voice ->
        ChoiceRow("voice ${n + 1}", voiceDetail(voice, mixed), if (voice.name == chosen) Lead.PICKED else Lead.UNPICKED, false) { onPick(voice.name) }
    }
    if (found.isEmpty()) item(key = "m$title") { Quiet("none installed · tap to get one", onMore) }
}

// Android's own text-to-speech page, where an engine downloads more voices.
private fun openVoiceSettings(context: Context) {
    runCatching { context.startActivity(Intent("com.android.settings.TTS_SETTINGS").addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) }
}

// What voice mode reads with: the phone's own engine, whose voices are listed
// below, or one the desktop speaks in.
@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun DeskVoiceRow(voices: TalkVoices, onPick: (String) -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val picked by voices.picked.collectAsStateWithLifecycle()
    val offered by voices.offered.collectAsStateWithLifecycle()
    val previewing by voices.previewing.collectAsStateWithLifecycle()
    val failed by voices.failed.collectAsStateWithLifecycle()
    val options = listOf(DeskVoice(PHONE_VOICE, "phone")) + offered.orEmpty()
    val playing = options.firstOrNull { it.id == previewing }
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            options.forEach { option ->
                val on = option.id == picked
                Chip(option.label, if (on) scheme.primary else scheme.surfaceContainerHigh, if (on) scheme.onPrimary else scheme.onSurface) { onPick(option.id) }
            }
        }
        when {
            playing != null -> Text(
                if (playing.id == PHONE_VOICE) "playing the phone's voice" else "playing ${playing.label} · the first one after a while takes about ten seconds to load",
                style = MaterialTheme.typography.bodySmall,
                color = scheme.outline,
            )
            failed != null -> Text("the desktop voice did not speak: $failed", style = MaterialTheme.typography.bodySmall, color = scheme.error)
            offered == null -> Label("asking the desktop for its voices")
            offered.orEmpty().isEmpty() -> Label("the desktop voices are off")
        }
    }
}

// Opened by holding voice mode's button. Every tap plays the sample at once
// in what was just picked, so a voice is chosen by ear, not by its name.
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun VoiceSheet(store: Store, onDismiss: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val prefs = store.prefs
    val desk = store.talk.voices
    LaunchedEffect(desk) { desk.load() }
    DisposableEffect(desk) { onDispose { desk.stopPreview() } }
    var engine by remember { mutableStateOf(prefs.talkEngine) }
    val speaker = remember(engine) { Speaker(store.appContext, engine) }
    DisposableEffect(speaker) { onDispose { speaker.close() } }
    var voices by remember(speaker) { mutableStateOf<List<VoiceOption>?>(null) }
    var engines by remember { mutableStateOf(emptyList<Pair<String, String>>()) }
    var shownEngine by remember { mutableStateOf(engine) }
    LaunchedEffect(speaker) {
        voices = speaker.voices()
        engines = speaker.engines()
        shownEngine = engine.ifEmpty { speaker.defaultEngine() }
    }
    var pt by remember { mutableStateOf(prefs.talkVoicePt) }
    var en by remember { mutableStateOf(prefs.talkVoiceEn) }
    var rate by remember { mutableFloatStateOf(prefs.talkRate) }
    var lastLang by remember { mutableStateOf("pt") }
    val scope = rememberCoroutineScope()
    val context = LocalContext.current
    val more = { openVoiceSettings(context) }
    fun preview(lang: String) {
        lastLang = lang
        desk.stopPreview()
        val voice = if (lang == "en") en else pt
        scope.launch { speaker.say(previewLine(lang), lang, voice, rate) }
    }
    ModalBottomSheet(onDismissRequest = onDismiss, sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true), containerColor = scheme.surfaceContainer) {
        LazyColumn(contentPadding = PaddingValues(start = 14.dp, end = 14.dp, bottom = 28.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            item(key = "title") { Label("voice mode's voice · tap one to hear it") }
            item(key = "desk") {
                DeskVoiceRow(desk) { id ->
                    speaker.stop()
                    desk.pick(id)
                }
            }
            if (engines.size > 1) item(key = "engines") {
                Row(modifier = Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    engines.forEach { (name, label) ->
                        val on = name == shownEngine
                        Chip(label, if (on) scheme.primary else scheme.surfaceContainerHigh, if (on) scheme.onPrimary else scheme.onSurface) {
                            if (!on) {
                                engine = name
                                shownEngine = name
                                prefs.talkEngine = name
                                pt = ""
                                en = ""
                                prefs.talkVoicePt = ""
                                prefs.talkVoiceEn = ""
                            }
                        }
                    }
                }
            }
            item(key = "speed") { Label("speed", modifier = Modifier.padding(top = 10.dp)) }
            item(key = "rates") {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    TALK_RATES.forEach { option ->
                        val on = option == rate
                        Chip(rateLabel(option), if (on) scheme.primary else scheme.surfaceContainerHigh, if (on) scheme.onPrimary else scheme.onSurface) {
                            rate = option
                            prefs.talkRate = option
                            val reader = desk.picked.value
                            if (reader == PHONE_VOICE) preview(lastLang) else desk.pick(reader)
                        }
                    }
                }
            }
            voiceChoices("português", voices?.let { voicesFor("pt", it) }, pt, more) { picked ->
                pt = picked
                prefs.talkVoicePt = picked
                preview("pt")
            }
            voiceChoices("english", voices?.let { voicesFor("en", it) }, en, more) { picked ->
                en = picked
                prefs.talkVoiceEn = picked
                preview("en")
            }
        }
    }
}
