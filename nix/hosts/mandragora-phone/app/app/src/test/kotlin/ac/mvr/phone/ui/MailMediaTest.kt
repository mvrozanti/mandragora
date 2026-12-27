package ac.mvr.phone.ui

import ac.mvr.phone.lockout.FakeDesk
import ac.mvr.phone.lockout.NoSharedStorage
import ac.mvr.phone.lockout.Phone
import ac.mvr.phone.net.MailFile
import ac.mvr.phone.net.MailMessageDetail
import android.app.Application
import android.content.ClipboardManager
import android.content.Intent
import android.net.Uri
import androidx.compose.ui.test.SemanticsMatcher
import androidx.compose.ui.test.hasContentDescription
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.longClick
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performTouchInput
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

@RunWith(RobolectricTestRunner::class)
@Config(application = Application::class, sdk = [34], shadows = [NoSharedStorage::class])
class MailMediaTest {
    @get:Rule
    val rule = createComposeRule()

    private val desk = FakeDesk()
    private val phone by lazy { Phone(rule, desk) }
    private val picture = hasContentDescription("cat.png")
    private val clip = hasText("clip.mp4")

    private val message = MailMessageDetail(
        id = "m@example.org",
        images = listOf(MailFile(part = "2", type = "image/png", name = "cat.png")),
        files = listOf(MailFile(part = "3", type = "video/mp4", name = "clip.mp4", disposition = "attachment")),
    )

    @Before
    fun show() {
        desk.answers["/api/mail/file"] = "bytes"
        rule.setContent { MailMedia(phone.store, message) }
        phone.within(5, "the picture shows") { rule.onAllNodes(picture).fetchSemanticsNodes().isNotEmpty() }
    }

    @After
    fun stop() = desk.close()

    private fun hold(what: SemanticsMatcher) {
        rule.onNode(what).performTouchInput { longClick() }
        phone.settle()
    }

    private fun offered(label: String) = rule.onAllNodes(hasText(label)).fetchSemanticsNodes().isNotEmpty()

    private fun choose(label: String) {
        rule.onNode(hasText(label)).performClick()
        phone.settle()
    }

    // One test, not two: Android's FileProvider remembers the first test's folders for the whole run.
    @Test
    fun whatIsHeldReachesOtherApps() {
        copiesAPicture()
        sharesAVideo()
    }

    private fun copiesAPicture() {
        hold(picture)
        assertTrue(listOf("save to the phone", "share", "copy picture", "open with another app").all(::offered))
        choose("copy picture")
        val clipboard = phone.app.getSystemService(ClipboardManager::class.java)
        phone.within(5, "it is on the clipboard") { clipboard.primaryClip != null }
        val held = clipboard.primaryClip
        assertEquals("image/png", held?.description?.getMimeType(0))
        assertEquals("content", held?.getItemAt(0)?.uri?.scheme)
    }

    private fun sharesAVideo() {
        hold(clip)
        assertTrue("only a picture is copied", !offered("copy picture"))
        choose("share")
        var chooser: Intent? = null
        phone.within(5, "Android's share list opens") { chooser = chooser ?: shadowOf(phone.app).nextStartedActivity; chooser != null }
        val sent = chooser?.getParcelableExtra(Intent.EXTRA_INTENT, Intent::class.java)
        assertEquals("video/mp4", sent?.type)
        val uri = sent?.getParcelableExtra(Intent.EXTRA_STREAM, Uri::class.java)
        assertEquals("bytes", uri?.let { phone.app.contentResolver.openInputStream(it) }?.use { it.readBytes().decodeToString() })
    }

    @Test
    fun aTapOpensItInTheViewer() {
        rule.onNode(clip).performClick()
        phone.within(5, "the viewer has it") { phone.store.viewer.viewing.value?.name == "clip.mp4" }
    }
}
