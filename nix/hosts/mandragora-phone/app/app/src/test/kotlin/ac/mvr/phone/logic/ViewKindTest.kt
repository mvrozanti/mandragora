package ac.mvr.phone.logic

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class ViewKindTest {
    @Test
    fun everyKindFindsItsViewer() {
        assertEquals(ViewKind.IMAGE, viewKind("a.jpg", "image/jpeg"))
        assertEquals(ViewKind.VIDEO, viewKind("a.mp4", "video/mp4"))
        assertEquals(ViewKind.AUDIO, viewKind("a.opus", "audio/ogg"))
        assertEquals(ViewKind.AUDIO, viewKind("a.ogg", "application/ogg"))
        assertEquals(ViewKind.PDF, viewKind("a.pdf", "application/pdf"))
        assertEquals(ViewKind.TEXT, viewKind("a.json", "application/json"))
        assertEquals(ViewKind.TEXT, viewKind("Makefile", null))
        assertEquals(ViewKind.WEB, viewKind("a.html", "text/html"))
        assertEquals(ViewKind.OTHER, viewKind("a.svg", "image/svg+xml"))
        assertEquals(ViewKind.OTHER, viewKind("a.woff", "font/woff"))
    }

    @Test
    fun officeIsKnownByNameOrByType() {
        assertEquals(ViewKind.OFFICE, viewKind("Contrato.DOCX", null))
        assertEquals("docx", officeKind("Contrato.DOCX", null))
        assertEquals("xls", officeKind("file", "application/vnd.ms-excel"))
        assertNull(officeKind("a.pdf", "application/pdf"))
    }

    @Test
    fun typescriptIsNotAVideo() = assertEquals(ViewKind.TEXT, viewKind("index.ts", "video/mp2ts"))

    @Test
    fun aVagueTypeGivesWayToTheEnding() {
        assertEquals("application/pdf", knownType("application/octet-stream", "application/pdf"))
        assertEquals("image/png", knownType("IMAGE/PNG; q=1", "application/pdf"))
        assertNull(knownType(null, null))
    }

    @Test
    fun aStrangersNameStaysInsideItsFolder() {
        assertEquals("passwd", safeName("../../etc/passwd"))
        assertEquals("file", safeName(".."))
        assertEquals("file", safeName(""))
        assertEquals("a_b.txt", safeName("a\nb.txt"))
        assertEquals("foto de férias.jpg", safeName("foto de férias.jpg"))
    }

    @Test
    fun aPageSlidesNoFurtherThanItsEdge() {
        assertEquals(0f, panLimit(1000f, 1f), 0f)
        assertEquals(500f, panLimit(1000f, 2f), 0f)
    }
}
