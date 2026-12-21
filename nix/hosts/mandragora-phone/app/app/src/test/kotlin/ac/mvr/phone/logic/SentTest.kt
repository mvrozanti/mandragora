package ac.mvr.phone.logic

import ac.mvr.phone.net.CodeEntry
import ac.mvr.phone.net.CodeMessage
import ac.mvr.phone.net.CodePart
import ac.mvr.phone.net.ToolState
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonArray
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class SentTest {

    private fun sent(vararg files: Any?, caption: String? = null) = CodePart(
        id = "s", messageID = "m", type = "tool", tool = "SendUserFile",
        state = ToolState(input = buildJsonObject {
            put("files", buildJsonArray { files.forEach { add(if (it is String) JsonPrimitive(it) else JsonPrimitive(it as Number?)) } })
            caption?.let { put("caption", it) }
        }),
    )

    @Test
    fun readsTheFilesAndCaptionASessionSent() {
        val part = sent("/home/m/out/a.m4a", "  rel/b.pdf ", "", 3, caption = "four samples")
        assertTrue(isSentFiles(part))
        assertEquals(listOf("/home/m/out/a.m4a", "rel/b.pdf"), sentFiles(part))
        assertEquals("four samples", sentCaption(part))
        assertNull(sentCaption(sent("/x")))
    }

    @Test
    fun namesAFileAndItsFolderTheWayTheScreenShowsThem() {
        assertEquals("a.m4a", fileName("/home/m/.local/state/out/a.m4a"))
        assertEquals("~/.local/state/out", fileFolder("/home/m/.local/state/out/a.m4a"))
        assertEquals("b.pdf", fileName("b.pdf"))
        assertEquals("", fileFolder("b.pdf"))
    }

    @Test
    fun textOpensInTheAppAndMediaGoesToThePhonesApps() {
        assertTrue(mayBeText(null))
        assertTrue(mayBeText("text/plain"))
        assertTrue(mayBeText("application/json"))
        assertFalse(mayBeText("text/html"))
        assertFalse(mayBeText("application/pdf"))
        assertFalse(mayBeText("audio/mpeg"))
        assertFalse(mayBeText("image/png"))
    }

    @Test
    fun readsTextAndRefusesBinary() {
        assertEquals("{ pkgs, ... }:\nação\n", textOf("{ pkgs, ... }:\nação\n".toByteArray()))
        assertNull(textOf(byteArrayOf(0x50, 0x4b, 0x03, 0x04, 0x00, 0x14)))
        assertNull(textOf(byteArrayOf(0x66, 0xff.toByte(), 0xfe.toByte(), 0x41)))
        // The cut lands inside an "é": the half character is dropped, the text kept.
        val long = ("a" + "é".repeat(TEXT_VIEW_BYTES / 2 + 10)).toByteArray()
        val cut = long.copyOf(TEXT_VIEW_BYTES + 1)
        assertEquals(1 + (TEXT_VIEW_BYTES - 1) / 2, textOf(cut)?.length)
    }

    @Test
    fun sentFilesStayOutOfTheFoldedCalls() {
        val bash = CodePart(id = "b1", messageID = "m", type = "tool", tool = "Bash")
        val bash2 = CodePart(id = "b2", messageID = "m", type = "tool", tool = "Bash")
        val file = sent("/tmp/x.png")
        assertFalse(isCall(file))
        val shown = squashCalls(listOf(CodeEntry(CodeMessage(id = "a", role = "assistant"), listOf(bash, bash2, file))))
        assertEquals(2, shown.size)
        assertEquals(listOf("b1", "b2"), (shown[0] as ShownCalls).parts.map { it.id })
        assertEquals(listOf("s"), (shown[1] as ShownEntry).parts.map { it.id })
    }
}
