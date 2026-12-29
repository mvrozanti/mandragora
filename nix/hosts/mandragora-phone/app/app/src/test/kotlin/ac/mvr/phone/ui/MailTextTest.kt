package ac.mvr.phone.ui

import ac.mvr.phone.lockout.FakeDesk
import ac.mvr.phone.lockout.NoSharedStorage
import ac.mvr.phone.lockout.Phone
import ac.mvr.phone.net.MailLink
import ac.mvr.phone.net.MailMessageDetail
import android.app.Application
import android.content.Intent
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.test.click
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.junit4.createComposeRule
import androidx.compose.ui.test.performTouchInput
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.GraphicsMode

@RunWith(RobolectricTestRunner::class)
@Config(application = Application::class, sdk = [34], shadows = [NoSharedStorage::class])
// The default mode gives words no size, so there would be no link to hit.
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class MailTextTest {
    @get:Rule
    val rule = createComposeRule()

    private val desk = FakeDesk()
    private val phone by lazy { Phone(rule, desk) }

    @After
    fun stop() = desk.close()

    @Test
    fun onlyATapOnTheLinkOpensIt() {
        // Android takes a tap up to 48 dp around a small target for one on it, so the words sit well apart.
        val above = "Hello" + "\n".repeat(6)
        val message = MailMessageDetail(text = above + "View order", links = listOf(MailLink(above.length, above.length + 10, "https://shop.example/1?a=b")))
        rule.setContent { SelectionContainer { MailText(phone.store, message) } }
        val text = rule.onNode(hasText("View order", substring = true))
        text.performTouchInput { click(Offset(3f, 3f)) }
        phone.settle()
        assertNull(shadowOf(phone.app).nextStartedActivity)
        text.performTouchInput { click(Offset(3f, height - 3f)) }
        phone.settle()
        val opened = shadowOf(phone.app).nextStartedActivity
        assertEquals(Intent.ACTION_VIEW to "https://shop.example/1?a=b", opened?.action to opened?.dataString)
    }
}
