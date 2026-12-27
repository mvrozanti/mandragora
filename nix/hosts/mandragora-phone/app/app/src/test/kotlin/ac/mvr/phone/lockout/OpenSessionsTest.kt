package ac.mvr.phone.lockout

import android.app.Application
import androidx.compose.ui.test.junit4.createComposeRule
import kotlinx.coroutines.runBlocking
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

// 2026-12-27: sessions running on the desktop were missing from the phone.
// Whatever is open there is on the list here, whichever folder it is in.
@RunWith(RobolectricTestRunner::class)
@Config(application = Application::class, sdk = [34], shadows = [NoSharedStorage::class])
class OpenSessionsTest {
    @get:Rule
    val rule = createComposeRule()

    private val desk = FakeDesk()

    @After
    fun stop() = desk.close()

    private fun session(id: String, directory: String) =
        """{"id": "$id", "title": "$id", "directory": "$directory", "live": {"name": "$id", "status": "idle"}}"""

    private fun listed(privateFolders: Set<String>): Set<String> {
        val phone = Phone(rule, desk)
        phone.store.prefs.pluginFolders = privateFolders
        runBlocking { phone.store.code.refresh() }
        return phone.store.code.sessions.value.map { it.id }.toSet()
    }

    @Test
    fun anOpenSessionOutsideTheBusiestFoldersIsListed() {
        val folders = (1..9).map { "/home/m/Projects/p$it" }
        desk.answers["/project"] = folders.mapIndexed { n, dir -> """{"id": "$dir", "worktree": "$dir", "time": {"updated": ${100 - n}}}""" }.joinToString(",", "[", "]")
        desk.answers["/session?limit=1"] = folders.joinToString(",", "[", "]") { session(it.substringAfterLast('/'), it) }
        assertEquals((1..9).map { "p$it" }.toSet(), listed(emptySet()))
    }

    @Test
    fun onlyAPluginsOwnFolderIsLeftOut() {
        val own = "/home/m/.local/share/slot/chat"
        desk.answers["/session?limit=1"] = "[${session("project", "/home/m/Projects/x")}, ${session("own", own)}]"
        assertEquals(setOf("project"), listed(setOf(own)))
    }
}
