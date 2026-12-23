package ac.mvr.phone.lockout

import android.app.Application
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.test.hasContentDescription
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.onLast
import androidx.compose.ui.test.performSemanticsAction
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

// Voice mode's voice is chosen in one place, the sheet the held waveform
// opens; the model sheet is about the session only.
@RunWith(RobolectricTestRunner::class)
@Config(application = Application::class, sdk = [34], qualifiers = "w384dp-h832dp-xhdpi", shadows = [NoSharedStorage::class])
class VoicePickerTest {
    @get:Rule
    val rule = createComposeRule()

    private val desk = FakeDesk()
    private lateinit var phone: Phone

    @Before
    fun start() {
        rule.mainClock.autoAdvance = false
        desk.answers["/api/stt/voices"] = """{"voices": [{"id": "calm", "label": "calm"}, {"id": "expressive", "label": "expressive"}]}"""
        phone = Phone(rule, desk)
        phone.open(ONE)
        phone.show()
        phone.settle()
    }

    @After
    fun stop() = desk.close()

    private fun shows(text: String) = rule.onAllNodes(hasText(text, ignoreCase = true)).fetchSemanticsNodes().isNotEmpty()

    @Test
    fun theModelSheetHasNoVoice() {
        rule.onAllNodes(hasText("model", substring = true)).onLast().performSemanticsAction(SemanticsActions.OnClick)
        phone.within(3, "the model sheet opens") { shows("effort") && shows("mode") }
        assertFalse("no voice in the model sheet", shows("expressive") || shows("phone") || shows("voice · tap one to hear it"))
        assertFalse("the model sheet does not ask for voices", "/api/stt/voices" in desk.asked)
    }

    @Test
    fun holdingTheWaveformPicksADesktopVoice() {
        rule.onNode(hasContentDescription("voice mode")).performSemanticsAction(SemanticsActions.OnLongClick)
        phone.within(3, "the desktop's voices are listed") { shows("phone") && shows("calm") && shows("expressive") }
        rule.onNode(hasText("expressive")).performSemanticsAction(SemanticsActions.OnClick)
        phone.within(3, "the voice is kept") { phone.store.prefs.talkDesk == "expressive" }
        assertEquals("expressive", phone.store.talk.voices.picked.value)
        phone.within(3, "a line is played in it") { "/api/stt/speak" in desk.asked }
        assertTrue("speed is in the same sheet", shows("speed"))
    }
}
