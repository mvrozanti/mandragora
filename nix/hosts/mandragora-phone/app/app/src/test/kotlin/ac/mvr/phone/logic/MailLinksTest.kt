package ac.mvr.phone.logic

import ac.mvr.phone.net.MailLink
import ac.mvr.phone.net.parseMailMessage
import org.junit.Assert.assertEquals
import org.junit.Test

class MailLinksTest {
    private val long = "https://click.shop.example/ls/click?upn=" + "x".repeat(200)

    private fun shown(text: String, vararg links: MailLink) = mailSpans(text, links.toList()).joinToString("") { if (it.url == null) it.text else "[${it.text}]" }

    @Test
    fun aLinkKeepsItsWordsAndItsAddress() {
        val detail = parseMailMessage("""{"text": "🎉 View order.", "links": [{"start": 3, "end": 13, "url": "$long"}]}""")
        assertEquals(listOf(MailSpan("🎉 "), MailSpan("View order", long), MailSpan(".")), mailSpans(detail.text, detail.links))
    }

    @Test
    fun anAddressInTheTextIsALinkAndALongOneIsOnlyItsSite() {
        assertEquals(listOf(MailSpan("see "), MailSpan("click.shop.example/…", long), MailSpan(", ok")), mailSpans("see $long, ok", emptyList()))
        assertEquals("([meet.example/abc]) <[a.example]> [[b.example]]", shown("(https://meet.example/abc) <https://www.a.example/> [https://b.example]"))
        assertEquals("[a.example/x_(y)].", shown("https://a.example/x_(y)."))
        assertEquals("no links", shown("no links"))
        assertEquals("", shown(""))
    }

    @Test
    fun aLinkWhoseWordsAreItsAddressIsShortToo() {
        assertEquals("[click.shop.example/…]", shown(long, MailLink(0, long.length, long)))
    }

    @Test
    fun aLinkThatNamesAnotherSiteShowsTheRealOne() {
        assertEquals("evil.example", otherSite("www.bank.example.org", "https://evil.example/login"))
        assertEquals("evil.example", otherSite("Open https://bank.com now", "https://bank.com@evil.example/login"))
        assertEquals("evil.example", otherSite("bank.com", "https://evil.example\\@bank.com"))
        assertEquals("evil.com.br", otherSite("banco.com.br", "https://evil.com.br:443/"))
        assertEquals("[bank.com] (evil.example)!", shown("bank.com!", MailLink(0, 8, "https://evil.example/")))
    }

    @Test
    fun aLinkToTheSiteItNamesOrThatNamesNoneIsLeftAlone() {
        assertEquals(null, otherSite("shop.com", "https://click.shop.com/abc"))
        assertEquals(null, otherSite("loja.com.br", "https://www.loja.com.br/abc"))
        assertEquals(null, otherSite("View order", long))
        assertEquals(null, otherSite("ana@example.org", "https://other.example/"))
        assertEquals(null, otherSite("example.org", "mailto:ana@other.example"))
    }

    @Test
    fun linksOutsideTheTextOrOnTopOfEachOtherAreCutToFit() {
        assertEquals("[abc][de]", shown("abcde", MailLink(0, 3, "https://a.example"), MailLink(2, 99, "https://b.example"), MailLink(50, 60, "https://c.example")))
    }
}
