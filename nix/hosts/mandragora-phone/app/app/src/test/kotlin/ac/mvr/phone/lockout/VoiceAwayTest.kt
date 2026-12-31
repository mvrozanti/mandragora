package ac.mvr.phone.lockout

import ac.mvr.phone.net.CodeEntry
import ac.mvr.phone.net.CodeMessage
import ac.mvr.phone.net.CodePart
import ac.mvr.phone.net.json
import ac.mvr.phone.state.TalkPhase
import ac.mvr.phone.ui.CodeScreen
import android.Manifest
import android.app.Application
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.test.junit4.createComposeRule
import kotlinx.serialization.encodeToString
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import java.io.File

private const val EVENTS = """data: {"type": "server.connected", "properties": {}}

data: {"type": "session.idle", "properties": {"sessionID": "one"}}

"""

// 2026-12-31: voice mode ended the moment he opened another app. TalkService
// does not run here, so a test says itself whether it holds the microphone.
@RunWith(RobolectricTestRunner::class)
@Config(application = Application::class, sdk = [34], qualifiers = "w384dp-h832dp-xhdpi", shadows = [NoSharedStorage::class])
class VoiceAwayTest {
    @get:Rule
    val rule = createComposeRule()

    private val desk = FakeDesk()
    private lateinit var phone: Phone
    private var onScreen by mutableStateOf(true)
    private val talk get() = phone.store.talk

    @Before
    fun listening() {
        rule.mainClock.autoAdvance = false
        desk.answers["/event"] = EVENTS
        phone = Phone(rule, desk)
        shadowOf(phone.app).grantPermissions(Manifest.permission.RECORD_AUDIO)
        phone.open(ONE)
        rule.setContent { if (onScreen) CodeScreen(phone.store) {} }
        phone.settle()
        phone.tap("voice mode")
        phone.within(3, "voice mode listens") { talk.phase.value == TalkPhase.LISTENING }
    }

    @After
    fun stop() = desk.close()

    private fun openAnotherApp(serviceUp: Boolean) {
        talk.outlivesScreen = serviceUp
        phone.store.foreground.value = false
        phone.settle()
    }

    private fun answered(prompt: String, reply: String) = json.encodeToString(
        listOf(
            CodeEntry(CodeMessage("u1", "one", "user"), listOf(CodePart("p1", "u1", "one", "text", prompt))),
            CodeEntry(CodeMessage("a1", "one", "assistant"), listOf(CodePart("p2", "a1", "one", "text", reply))),
        ),
    )

    // A whole turn behind another app, with the activity gone too, as Android
    // does when that app needs the memory.
    @Test
    fun aTurnGoesThroughBehindAnotherApp() {
        assertEquals("the service was asked for", "ac.mvr.phone.play.TalkService", shadowOf(phone.app).peekNextStartedService()?.component?.className)
        openAnotherApp(serviceUp = true)
        onScreen = false
        phone.settle()
        assertEquals("still listening", TalkPhase.LISTENING, talk.phase.value)
        File(phone.app.cacheDir, "talk.m4a").writeText("a clip")
        rule.runOnUiThread { talk.act() }
        phone.within(5, "what he said reaches the session") { desk.got.any { it.session == "one" && it.text.startsWith("said aloud") } }
        desk.answers["/session/one/message"] = answered(desk.got.single().text, "All done.")
        phone.within(8, "the reply is read out") { talk.phase.value == TalkPhase.SPEAKING }
    }

    @Test
    fun comingBackFindsItStillOn() {
        openAnotherApp(serviceUp = true)
        phone.store.foreground.value = true
        phone.settle()
        assertEquals(TalkPhase.LISTENING, talk.phase.value)
        phone.tap("end voice mode")
        assertNull("and it ends as before", talk.phase.value)
    }

    @Test
    fun itEndsWhenNothingHoldsTheMicrophone() {
        openAnotherApp(serviceUp = false)
        assertNull(talk.phase.value)
    }

    @Test
    fun leavingTheScreenInsideTheAppEndsIt() {
        talk.outlivesScreen = true
        onScreen = false
        phone.settle()
        assertNull(talk.phase.value)
    }
}
