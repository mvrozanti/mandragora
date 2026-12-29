package ac.mvr.phone.logic

import ac.mvr.phone.net.MailLink

private const val ADDRESS_MAX = 40

private val rawAddress = Regex("""https?://[^\s<>"]+""", RegexOption.IGNORE_CASE)
private val siteName = Regex("""(?<![@\w.-])(?:https?://)?((?:[\w-]+\.)+\p{L}{2,})(?![\w@])""", RegexOption.IGNORE_CASE)

/** A stretch of a mail as the screen shows it; [url] is what a tap on it opens. */
data class MailSpan(val text: String, val url: String? = null)

/**
 * The text of a mail cut at its links. An address written out in full is a link too, shown short, and a link
 * whose words name one site while it opens another has the real one behind it.
 */
fun mailSpans(text: String, links: List<MailLink>): List<MailSpan> {
    val out = ArrayList<MailSpan>()
    var at = 0
    for (link in links.sortedBy { it.start }) {
        val start = link.start.coerceIn(at, text.length)
        val end = link.end.coerceIn(start, text.length)
        if (start == end) continue
        out += rawSpans(text.substring(at, start))
        val label = text.substring(start, end)
        out += MailSpan(if (rawAddress.matches(label)) shortAddress(label) else label, link.url)
        otherSite(label, link.url)?.let { out += MailSpan(" ($it)") }
        at = end
    }
    return out + rawSpans(text.substring(at))
}

private fun rawSpans(text: String): List<MailSpan> {
    val out = ArrayList<MailSpan>()
    var at = 0
    for (match in rawAddress.findAll(text)) {
        val url = withoutTail(match.value)
        if (match.range.first > at) out += MailSpan(text.substring(at, match.range.first))
        out += MailSpan(shortAddress(url), url)
        at = match.range.first + url.length
    }
    if (at < text.length) out += MailSpan(text.substring(at))
    return out
}

/** The address without the full stop or bracket of the sentence around it. */
private fun withoutTail(found: String): String {
    var url = found
    while (true) {
        val last = url.last()
        val loose = last in ".,;:!?'*" || (last == ')' && url.count { it == '(' } < url.count { it == ')' }) || (last == ']' && '[' !in url)
        if (!loose) return url
        url = url.dropLast(1)
    }
}

/** An address as a person would say it: whole when it is short, else the site it opens. */
fun shortAddress(url: String): String {
    val bare = url.substringAfter("://").removePrefix("www.").removeSuffix("/")
    return if (bare.length <= ADDRESS_MAX) bare else "${linkSite(url)}/…"
}

/** The site an address opens. What stands before an "@" is a user name, however much it looks like a site. */
fun linkSite(url: String): String =
    url.substringAfter("://", "").takeWhile { it !in "/?#\\" }.substringAfterLast('@').substringBefore(':').lowercase().removePrefix("www.")

/** The site [url] opens when [label] names another one, else null. */
fun otherSite(label: String, url: String): String? {
    val real = linkSite(url)
    if (real.isEmpty()) return null
    val named = siteName.findAll(label).map { it.groupValues[1].lowercase() }.toList()
    return real.takeIf { named.any { owner(it) != owner(real) } }
}

/** The part of a site's name its owner registered: `example.com` of `mail.example.com`, `example.com.br` of `www.example.com.br`. */
private fun owner(site: String): String {
    val names = site.split('.')
    val country = names.size > 2 && names.last().length == 2 && names[names.size - 2].length <= 3
    return names.takeLast(if (country) 3 else 2).joinToString(".")
}
