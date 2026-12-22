package ac.mvr.phone.lockout

import ac.mvr.phone.net.CodeCommand
import ac.mvr.phone.net.json
import ac.mvr.phone.state.CodeStore
import ac.mvr.phone.state.TalkPhase
import android.Manifest
import android.app.Application
import androidx.compose.ui.test.junit4.createComposeRule
import kotlinx.serialization.encodeToString
import org.junit.After
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.ParameterizedRobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config

// With everything that can sit above the message box there at once, the box
// and its send button are still wholly on the screen: with the keyboard up,
// on its side, on a small phone, and with the largest letters.
@RunWith(ParameterizedRobolectricTestRunner::class)
@Config(application = Application::class, sdk = [34], shadows = [NoSharedStorage::class])
class BoxRoomTest(private val screen: String, private val letters: Float) {
    @get:Rule
    val rule = createComposeRule()

    private val desk = FakeDesk()

    @After
    fun stop() = desk.close()

    @Test
    fun theBoxKeepsItsRoom() {
        rule.mainClock.autoAdvance = false
        RuntimeEnvironment.setQualifiers("$screen-xhdpi")
        RuntimeEnvironment.setFontScale(letters)
        desk.answers["/command"] = json.encodeToString(List(60) { CodeCommand("command$it", "what it does") })
        val phone = Phone(rule, desk)
        shadowOf(phone.app).grantPermissions(Manifest.permission.RECORD_AUDIO)
        phone.open(ONE)
        phone.show()
        phone.settle()
        phone.boxIsThere("empty")
        rule.runOnUiThread { phone.store.code.attachments.value = List(5) { CodeStore.Attachment("/tmp/$it.txt", null, picture = false) } }
        phone.store.reachable.value = false
        phone.store.notice.value = "something went wrong, and it takes a while to say what ".repeat(5)
        phone.type("/")
        rule.runOnUiThread { phone.store.talk.start() }
        phone.within(3, "voice mode listens") { phone.store.talk.phase.value == TalkPhase.LISTENING }
        phone.within(3, "commands are offered") { phone.store.code.commands.value.isNotEmpty() }
        phone.settle()
        phone.boxIsThere("everything above it")
        phone.sendIsThere("everything above it")
        phone.type("a long message\n".repeat(40))
        phone.boxIsThere("a long message")
        phone.sendIsThere("a long message")
    }

    companion object {
        @JvmStatic
        @ParameterizedRobolectricTestRunner.Parameters(name = "{0}, letters x{1}")
        fun screens(): List<Array<Any>> = listOf("w384dp-h832dp", "w384dp-h460dp", "w320dp-h260dp", "w832dp-h384dp", "w832dp-h170dp")
            .flatMap { screen -> listOf(1f, 2f).map { arrayOf(screen, it) } }
    }
}
