package ac.mvr.phone.logic

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class PrivateTest {

    private val folder = "/home/m/.local/share/slot/chat"
    private val project = "/home/m/Projects/x"

    @Test
    fun thePluginFolderAndWhatIsInsideItAreHidden() {
        assertTrue(privateFolder(folder, setOf(folder)))
        assertTrue(privateFolder("$folder/", setOf(folder)))
        assertTrue(privateFolder("$folder/notes", setOf("/home/m/.local/share/other", "$folder/")))
    }

    @Test
    fun neighboursAndUnsetFoldersStayVisible() {
        assertFalse(privateFolder("/home/m/.local/share/slot/chatter", setOf(folder)))
        assertFalse(privateFolder(project, setOf(folder)))
        assertFalse(privateFolder(folder, emptySet()))
        assertFalse(privateFolder("/", setOf("")))
    }

    @Test
    fun aPluginThatChatsInAProjectDoesNotHideTheProject() {
        val hidden = pluginFolders(listOf("a", "b"), mapOf("a" to project, "b" to folder), before = setOf(project))
        assertEquals(setOf(folder), hidden)
        assertFalse(privateFolder(project, hidden))
    }

    @Test
    fun aPluginThatDoesNotAnswerStaysPrivate() {
        assertEquals(setOf(folder), pluginFolders(listOf("a", "b"), mapOf("a" to project), before = setOf(folder)))
        assertEquals(emptySet<String>(), pluginFolders(listOf("a"), mapOf("a" to null), before = setOf(folder)))
    }
}
