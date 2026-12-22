package ac.mvr.phone.lockout

import ac.mvr.phone.net.CodeSession
import ac.mvr.phone.state.Store
import ac.mvr.phone.ui.CodeScreen
import android.app.Application
import android.os.Environment
import android.os.Looper
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.semantics.getOrNull
import androidx.compose.ui.test.SemanticsMatcher
import androidx.compose.ui.test.hasContentDescription
import androidx.compose.ui.test.hasSetTextAction
import androidx.compose.ui.test.isEnabled
import androidx.compose.ui.test.junit4.ComposeContentTestRule
import androidx.compose.ui.test.onLast
import androidx.compose.ui.test.onRoot
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performTextInput
import androidx.compose.ui.unit.dp
import androidx.test.core.app.ApplicationProvider
import org.junit.Assert.assertTrue
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Implementation
import org.robolectric.annotation.Implements
import org.robolectric.shadows.ShadowEnvironment
import java.time.Duration

val ONE = CodeSession("one", "one", "/home/m/one").also { it.backend = "claude" }
val TWO = CodeSession("two", "two", "/home/m/two").also { it.backend = "claude" }

private val BOX = hasSetTextAction() or SemanticsMatcher("a text field") { it.config.getOrNull(SemanticsProperties.EditableText) != null }
private const val STEP_MS = 50L

// Robolectric's phone has no shared storage, and asking about it crashes there.
@Implements(Environment::class)
class NoSharedStorage : ShadowEnvironment() {
    companion object {
        @JvmStatic
        @Implementation
        @Suppress("FunctionOnlyReturningConstant")
        fun isExternalStorageManager(): Boolean = false
    }
}

// The real code screen on the real store, talking to [desk].
class Phone(private val rule: ComposeContentTestRule, val desk: FakeDesk, knowsTheDesk: Boolean = true) {
    val app: Application = ApplicationProvider.getApplicationContext()
    val store = Store(app, "127.0.0.1").also {
        if (knowsTheDesk) it.learn(desk.config)
        it.reachable.value = true
        it.checking.value = false
        it.foreground.value = true
    }

    fun show() = rule.setContent { Box(Modifier.fillMaxSize()) { CodeScreen(store) {} } }

    fun open(session: CodeSession) {
        rule.runOnUiThread { store.code.open(session) }
        settle()
    }

    fun settle(ms: Long = 300) {
        val until = System.currentTimeMillis() + ms
        while (System.currentTimeMillis() < until) pass()
    }

    private fun pass() {
        shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(STEP_MS))
        rule.mainClock.advanceTimeBy(STEP_MS)
        Thread.sleep(STEP_MS / 5)
    }

    fun within(seconds: Int, what: String, test: () -> Boolean) {
        val until = System.currentTimeMillis() + seconds * 1_000
        while (!test()) {
            assertTrue("$what, within $seconds s", System.currentTimeMillis() < until)
            pass()
        }
        settle(100)
    }

    fun has(label: String): Boolean = rule.onAllNodes(hasContentDescription(label)).fetchSemanticsNodes().isNotEmpty()

    fun tap(label: String) {
        assertTrue("there is a \"$label\" button to tap", has(label))
        rule.onAllNodes(hasContentDescription(label)).onLast().performClick()
        settle(100)
    }

    fun type(text: String) {
        boxIsThere("before typing \"$text\"")
        rule.onNode(BOX).performTextInput(text)
        settle(100)
    }

    fun boxIsThere(moment: String) {
        val boxes = rule.onAllNodes(BOX and isEnabled()).fetchSemanticsNodes()
        assertTrue("$moment: the message box is there and takes words", boxes.size == 1 && boxes.single().config.contains(SemanticsActions.SetText))
        roomFor("the message box", moment, boxes.single().boundsInRoot.let { it.left to it.right }, boxes.single().boundsInRoot.let { it.top to it.bottom })
    }

    fun sendIsThere(moment: String) {
        val buttons = rule.onAllNodes(hasContentDescription("send")).fetchSemanticsNodes()
        assertTrue("$moment: there is a send button", buttons.size == 1)
        roomFor("the send button", moment, buttons.single().boundsInRoot.let { it.left to it.right }, buttons.single().boundsInRoot.let { it.top to it.bottom })
    }

    private fun roomFor(what: String, moment: String, across: Pair<Float, Float>, down: Pair<Float, Float>) {
        val root = rule.onRoot().fetchSemanticsNode().boundsInRoot
        val least = with(rule.density) { SMALLEST_TARGET.toPx() }
        val size = "$across x $down of $root"
        assertTrue("$moment: $what is wholly on the screen: $size", across.first >= 0 && across.second <= root.right && down.first >= 0 && down.second <= root.bottom)
        assertTrue("$moment: $what is big enough to hit: $size", across.second - across.first >= least && down.second - down.first >= least)
    }

    // The whole promise: words typed into the box of [session] reach it.
    fun reaches(session: CodeSession, moment: String) {
        val words = "are you there, ${session.id}"
        type(words)
        sendIsThere(moment)
        tap("send")
        within(PROMPT_SECONDS, "$moment: what he typed reaches session ${session.id}") { desk.got.any { it.session == session.id && it.text == words } }
        boxIsThere("$moment, after sending")
    }

    private companion object {
        val SMALLEST_TARGET = 40.dp
        const val PROMPT_SECONDS = 5
    }
}
