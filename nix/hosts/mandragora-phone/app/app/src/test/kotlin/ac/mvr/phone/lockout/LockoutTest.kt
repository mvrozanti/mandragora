package ac.mvr.phone.lockout

import ac.mvr.phone.logic.DictationPhase
import ac.mvr.phone.net.CodeCommand
import ac.mvr.phone.net.PermissionAsk
import ac.mvr.phone.net.QuestionAsk
import ac.mvr.phone.net.QuestionInfo
import ac.mvr.phone.net.QuestionOption
import ac.mvr.phone.net.ScreenAsk
import ac.mvr.phone.net.ScreenOption
import ac.mvr.phone.net.json
import ac.mvr.phone.state.TalkPhase
import android.Manifest
import android.app.Application
import android.net.Uri
import androidx.compose.ui.test.junit4.createComposeRule
import kotlinx.serialization.encodeToString
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import java.io.File
import java.io.InputStream

// 2026-12-22: one transcription that hung took the message box away in every
// session. Nothing may do that again, so each test here breaks one thing on the
// desktop and then does the only thing that matters: open a session, type,
// tap send, and see the words arrive. A new thing that can hang, fail or cover
// the box belongs in this list.
@RunWith(RobolectricTestRunner::class)
@Config(application = Application::class, sdk = [34], qualifiers = "w384dp-h832dp-xhdpi", shadows = [NoSharedStorage::class])
class LockoutTest {
    @get:Rule
    val rule = createComposeRule()

    private val desk = FakeDesk()
    private lateinit var phone: Phone

    @Before
    fun start() {
        rule.mainClock.autoAdvance = false
        phone = Phone(rule, desk)
        shadowOf(phone.app).grantPermissions(Manifest.permission.RECORD_AUDIO)
        phone.open(ONE)
        phone.show()
        phone.settle()
    }

    @After
    fun stop() = desk.close()

    private fun clip(name: String) = File(phone.app.cacheDir, name).apply { writeText("a clip") }

    private fun speak() {
        phone.tap("voice mode")
        phone.within(3, "voice mode listens") { phone.store.talk.phase.value == TalkPhase.LISTENING }
        clip("talk.m4a")
        phone.tap("send what was said")
        phone.within(3, "voice mode transcribes") { "/api/transcribe" in desk.asked }
    }

    private fun file(content: InputStream): Uri = Uri.parse("content://test/notes.txt").also {
        shadowOf(phone.app.contentResolver).registerInputStream(it, content)
    }

    private fun bothSessionsWork(moment: String) {
        phone.reaches(ONE, "$moment, same session")
        phone.open(TWO)
        phone.reaches(TWO, "$moment, another session")
    }

    @Test
    fun whenAllIsWell() = bothSessionsWork("all well")

    @Test
    fun whileVoiceModeListens() {
        phone.tap("voice mode")
        phone.within(3, "voice mode listens") { phone.store.talk.phase.value == TalkPhase.LISTENING }
        bothSessionsWork("voice mode listening")
    }

    @Test
    fun whileVoiceModeWaitsForATranscriptionThatNeverComes() {
        desk.silent += "/api/transcribe"
        speak()
        bothSessionsWork("voice transcription hung")
    }

    @Test
    fun voiceModeEndsAtOnceWhateverItWaitsFor() {
        desk.silent += "/api/transcribe"
        speak()
        phone.tap("end voice mode")
        phone.within(1, "voice mode is over") { phone.store.talk.phase.value == null }
        phone.within(2, "what was said is kept") { phone.store.dictation.phase.value == DictationPhase.KEPT }
        bothSessionsWork("voice mode ended while hung")
    }

    @Test
    fun whileADictationNeverComesBack() {
        desk.silent += "/api/transcribe"
        rule.runOnUiThread { phone.store.dictation.hear(clip("said.m4a"), "one") }
        phone.within(3, "it is transcribing") { "/api/transcribe" in desk.asked }
        bothSessionsWork("dictation hung")
    }

    @Test
    fun afterADictationFails() {
        desk.failing += "/api/transcribe"
        rule.runOnUiThread { phone.store.dictation.hear(clip("said.m4a"), "one") }
        phone.within(3, "it is kept") { "/api/transcribe" in desk.asked && phone.store.dictation.phase.value == DictationPhase.KEPT }
        bothSessionsWork("dictation failed")
    }

    // One message that hangs used to hold back every message to every session.
    @Test
    fun whileAnotherSessionTakesAMessageAndNeverAnswers() {
        desk.silent += "/session/one/prompt_async"
        phone.type("stuck")
        phone.tap("send")
        phone.within(3, "it is on its way") { "/session/one/prompt_async" in desk.asked }
        phone.open(TWO)
        phone.reaches(TWO, "another session's message hung")
    }

    @Test
    fun whileAnotherSessionsModelChangeNeverAnswers() {
        desk.silent += "/session/one/settings"
        rule.runOnUiThread { phone.store.code.pickEffort("high") }
        phone.within(3, "it is on its way") { "/session/one/settings" in desk.asked }
        phone.open(TWO)
        phone.reaches(TWO, "another session's model change hung")
    }

    @Test
    fun whileANewSessionNeverStarts() {
        desk.silent += "^/session$"
        rule.runOnUiThread { phone.store.code.startNew("/home/m/new") }
        phone.settle()
        phone.type("begin")
        phone.tap("send")
        phone.within(3, "it is on its way") { "/session" in desk.asked }
        phone.open(TWO)
        phone.reaches(TWO, "a new session hung")
    }

    @Test
    fun whileAnotherSessionIsStoppedAndNeverAnswers() {
        desk.silent += "/session/one/abort"
        rule.runOnUiThread { phone.store.code.stop() }
        phone.within(3, "it is on its way") { "/session/one/abort" in desk.asked }
        bothSessionsWork("stop hung")
    }

    @Test
    fun whileAnUploadNeverEnds() {
        desk.silent += "/upload"
        rule.runOnUiThread { phone.store.code.attach(listOf(file("notes".byteInputStream()))) }
        phone.within(3, "it is uploading") { "/upload" in desk.asked }
        phone.boxIsThere("upload hung")
        phone.tap("stop the upload")
        bothSessionsWork("upload hung, then stopped")
    }

    // The file comes from another app, which can stall for as long as it likes.
    @Test
    fun whileAFileNeverFinishesOpening() {
        val never = object : InputStream() {
            override fun read(): Int = runCatching { Thread.sleep(60_000) }.let { -1 }
        }
        rule.runOnUiThread { phone.store.code.attach(listOf(file(never))) }
        phone.within(3, "it is opening") { phone.store.code.uploading.value }
        phone.tap("stop the upload")
        bothSessionsWork("file never opened, then stopped")
    }

    // The sessions are served by another process than the phone bridge.
    @Test
    fun whileThePhoneBridgeIsDown() {
        phone.store.reachable.value = false
        phone.settle()
        bothSessionsWork("phone bridge down")
    }

    // The phone bridge tells the app where the sessions are, so the app has to
    // remember it: started anew with the bridge down, it knew of no session.
    @Test
    fun afterTheAppStartsAnewWithThePhoneBridgeDown() {
        val again = Phone(rule, desk, knowsTheDesk = false)
        rule.runOnUiThread { again.store.code.open(TWO) }
        rule.runOnUiThread { again.store.code.resend("still here") }
        again.within(5, "the words arrive") { desk.got.any { it.session == "two" && it.text == "still here" } }
    }

    // While a dialog is open the session takes no message, so its keys matter.
    @Test
    fun aKeyThatNeverLandsDoesNotHoldTheDialog() {
        desk.answers["/screen"] = json.encodeToString(listOf(ScreenAsk("x1", "one", title = "Trust this folder?", options = listOf(ScreenOption("1", "yes")))))
        desk.silent += "/session/one/screen"
        phone.open(TWO)
        phone.open(ONE)
        phone.within(3, "the dialog is up") { phone.store.code.screens.value.isNotEmpty() }
        val dialog = phone.store.code.screens.value.single()
        fun presses() = desk.asked.count { it == "/session/one/screen" }
        rule.runOnUiThread { phone.store.code.press(dialog, "1") }
        phone.within(3, "the key is on its way") { presses() == 1 }
        desk.silent.clear()
        phone.within(15, "he can press again") {
            rule.runOnUiThread { phone.store.code.press(dialog, "1") }
            presses() > 1
        }
    }

    @Test
    fun whileTheSessionWorks() {
        rule.runOnUiThread { phone.store.code.resend("a long task") }
        phone.within(3, "it is working") { phone.store.code.statuses.value["one"]?.type == "busy" }
        bothSessionsWork("session busy")
    }

    @Test
    fun whileQuestionsFillTheScreen() {
        val long = "Which of these should it be, given everything said above? ".repeat(12)
        val ids = listOf("one", "two")
        desk.answers["/screen"] = json.encodeToString(ids.map { ScreenAsk("x$it", it, title = long, body = long, options = List(9) { n -> ScreenOption("${n + 1}", long) }) })
        desk.answers["/question"] = json.encodeToString(ids.map { QuestionAsk("q$it", it, listOf(QuestionInfo(long, options = List(9) { n -> QuestionOption("$n $long") }))) })
        desk.answers["/permission"] = json.encodeToString(ids.map { PermissionAsk("p$it", it, long, List(20) { long }) })
        phone.open(TWO)
        phone.open(ONE)
        val dialogs = with(phone.store.code) { listOf(screens, questions, asks) }
        phone.within(3, "the dialogs are up") { dialogs.all { it.value.isNotEmpty() } }
        bothSessionsWork("dialogs open")
    }

    @Test
    fun whileCommandsAreOffered() {
        desk.answers["/command"] = json.encodeToString(List(60) { CodeCommand("command$it", "what it does") })
        phone.type("/")
        phone.within(3, "they are offered") { phone.store.code.commands.value.isNotEmpty() }
        phone.boxIsThere("commands offered")
        phone.sendIsThere("commands offered")
    }

    @Test
    fun whatDoesNotGoThroughComesBackToTheBox() {
        desk.failing += "/prompt_async"
        phone.type("keep this")
        phone.tap("send")
        phone.within(5, "the words are back") { phone.store.code.draft.value == "keep this" }
        phone.boxIsThere("send failed")
        desk.failing.clear()
        phone.tap("send")
        phone.within(5, "and go out the second time") { desk.got.any { it.text == "keep this" } }
    }

    // Everything that can hang does, at once, in the session he just left.
    @Test
    fun whileEverythingElseHangs() {
        desk.silent += listOf("/api/", "/upload", "/session/one/", "^/session$", "/provider", "/project", "/permission", "/question", "/screen", "/command")
        rule.runOnUiThread {
            phone.store.code.pickEffort("high")
            phone.store.code.resend("stuck")
            phone.store.code.attach(listOf(file("notes".byteInputStream())))
        }
        speak()
        phone.store.reachable.value = false
        phone.open(TWO)
        phone.reaches(TWO, "everything hung")
        assertEquals("nothing else was sent to it", 1, desk.got.count { it.session == "two" })
        assertTrue("voice mode is still there to end", phone.has("end voice mode"))
    }
}
