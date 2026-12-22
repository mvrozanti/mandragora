package ac.mvr.phone.logic

import ac.mvr.phone.net.DeskFile
import org.junit.Assert.assertEquals
import org.junit.Test

class FilesTest {
    private val home = "/home/m"

    private fun file(name: String, mtime: Long = 0, dir: Boolean = false) = DeskFile(name, "$home/$name", dir, 2048, mtime)

    @Test
    fun `the path starts at home inside it and at the root outside it`() {
        assertEquals(listOf(Crumb("home", home)), crumbs(home, home))
        assertEquals(listOf(Crumb("home", home), Crumb("a", "$home/a"), Crumb("b c", "$home/a/b c")), crumbs("$home/a/b c", home))
        assertEquals(listOf(Crumb("/", "/"), Crumb("etc", "/etc"), Crumb("nixos", "/etc/nixos")), crumbs("/etc/nixos", home))
        assertEquals(listOf(Crumb("/", "/")), crumbs("/", home))
        assertEquals("mm", folderName("/home/mm", home))
    }

    @Test
    fun `folders stay on top whatever the order`() {
        val listed = listOf(file("a", 1), file("b", 5), file("c", 2, dir = true), file("d", 9, dir = true))
        assertEquals(listOf("c", "d", "a", "b"), arranged(listed, newest = false).map { it.name })
        assertEquals(listOf("d", "c", "b", "a"), arranged(listed, newest = true).map { it.name })
    }

    @Test
    fun `dotfiles wait behind their count`() {
        val listed = listOf(file("a"), file(".b"), file(".c"))
        assertEquals(2, hiddenCount(listed))
        assertEquals(listOf("a"), visible(listed, false).map { it.name })
        assertEquals(3, visible(listed, true).size)
    }

    @Test
    fun `a caption tells size and age, a folder only its age`() {
        val now = 7_200_000L
        assertEquals("2.0 KB · 2 h ago", fileCaption(file("a"), now))
        assertEquals("2 h ago", fileCaption(file("a", dir = true), now))
        assertEquals("broken link", fileCaption(file("a").copy(broken = true), now))
    }

    @Test
    fun `a found file says where it is from here`() {
        assertEquals("", placeOf("$home/a.txt", home, home))
        assertEquals("x/y", placeOf("$home/x/y/a.txt", home, home))
        assertEquals("etc", placeOf("/etc/a", "/", home))
        assertEquals("~/z", placeOf("$home/z/a", "$home/x", home))
    }

    @Test
    fun `only the everyday folders that exist are offered`() {
        val listed = listOf(file("Music", dir = true), file("Downloads", dir = true), file("Documents"), file("tmp", dir = true))
        assertEquals(listOf("Downloads", "Music"), places(listed).map { it.name })
    }
}
