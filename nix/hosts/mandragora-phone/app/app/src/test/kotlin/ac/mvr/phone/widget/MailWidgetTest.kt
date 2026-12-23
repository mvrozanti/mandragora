package ac.mvr.phone.widget

import ac.mvr.phone.R
import ac.mvr.phone.logic.MailFit
import ac.mvr.phone.net.MailMessage
import ac.mvr.phone.net.MailState
import ac.mvr.phone.net.Palette
import android.app.Application
import android.content.Context
import android.view.View
import android.view.ViewGroup
import android.widget.FrameLayout
import android.widget.TextView
import org.junit.Assert.assertEquals
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.RuntimeEnvironment
import org.robolectric.annotation.Config

/** Inflates what the launcher is handed, so a view or a call a widget may not use fails here and not on the home screen. */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [29, 35], application = Application::class)
class MailWidgetTest {
    private val context: Context = RuntimeEnvironment.getApplication()

    private val inbox = MailState(
        messages = listOf(
            MailMessage(id = "1", from = "Ana Souza <ana@example.org>", subject = "newest, already read", date = 3.0),
            MailMessage(id = "2", from = "bank@example.org", subject = "waiting", date = 2.0, unread = true),
            MailMessage(id = "3", from = "Caio", subject = "third", date = 1.0),
            MailMessage(id = "4", from = "Dora", subject = "fourth", date = 0.0),
        ),
        unread = 1,
        syncedAt = 1_797_800_000.0,
    )

    private fun draw(state: MailState?, fit: MailFit = MailFit(3, footer = true), note: String? = null): View =
        MailWidget.render(context, state, Palette(), fit, note).apply(context, FrameLayout(context))

    private fun View.says(id: Int): String = findViewById<TextView>(id).text.toString()

    private fun View.shows(id: Int): Boolean = findViewById<View>(id).visibility == View.VISIBLE

    private fun View.rows(): List<View> = findViewById<ViewGroup>(R.id.mail_rows).let { list -> List(list.childCount) { list.getChildAt(it) } }

    @Test
    fun readMailIsShownLikeAnyOther() {
        val rows = draw(inbox).rows()
        assertEquals(listOf("Ana Souza", "bank@example.org", "Caio"), rows.map { it.says(R.id.mail_from) })
        assertEquals("newest, already read", rows.first().says(R.id.mail_subject))
        assertEquals(listOf(false, true, false), rows.map { it.shows(R.id.mail_dot) })
        assertEquals(true, rows.all { it.hasOnClickListeners() })
    }

    @Test
    fun aShortWidgetDropsRowsInsteadOfCuttingThem() {
        val low = draw(inbox, MailFit(2, footer = false), note = "checking hotmail…")
        assertEquals(2, low.rows().size)
        assertEquals(Triple("checking hotmail…", true, false), Triple(low.says(R.id.mail_note), low.shows(R.id.mail_note), low.shows(R.id.mail_footer)))
    }

    @Test
    fun theCountIsShownOnlyWhenSomethingWaits() {
        val waiting = draw(inbox)
        assertEquals("1" to true, waiting.says(R.id.mail_count) to waiting.shows(R.id.mail_unread_group))
        assertEquals(false, draw(inbox.copy(unread = 0)).shows(R.id.mail_unread_group))
    }

    @Test
    fun anEmptyFolderAndAnAbsentDesktopReadDifferently() {
        val empty = draw(MailState(folder = "Junk"))
        assertEquals(Triple("Junk", "nothing in this folder", true), Triple(empty.says(R.id.mail_title), empty.says(R.id.mail_empty), empty.shows(R.id.mail_empty)))
        assertEquals("waiting for the desktop", draw(null).says(R.id.mail_empty))
        assertEquals(false, draw(inbox).shows(R.id.mail_empty))
    }

    @Test
    fun theFooterSaysWhatIsWrong() {
        assertEquals("checking hotmail…", draw(inbox, note = "checking hotmail…").says(R.id.mail_footer))
        assertEquals(true, draw(inbox.copy(needsAuth = true)).says(R.id.mail_footer).startsWith("sign in on the desktop"))
        assertEquals(true, draw(inbox).findViewById<View>(R.id.mail_refresh).hasOnClickListeners())
    }
}
