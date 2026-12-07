package ac.mvr.phone.logic

private fun matchTerm(text: String, term: String): IntArray? {
    val hay = if (term == term.lowercase()) text.lowercase() else text
    var at = 0
    val pos = IntArray(term.length)
    for (i in term.indices) {
        val found = hay.indexOf(term[i], at)
        if (found < 0) return null
        pos[i] = found
        at = found + 1
    }
    var back = pos[pos.size - 1]
    for (j in term.length - 1 downTo 0) {
        val tight = hay.lastIndexOf(term[j], back)
        pos[j] = tight
        back = tight - 1
    }
    return pos
}

fun dirMatches(text: String, query: String): Boolean {
    val terms = query.trim().split(Regex("\\s+")).filter { it.isNotEmpty() }
    if (terms.isEmpty()) return true
    return terms.all { matchTerm(text, it) != null }
}

fun tilde(path: String, home: String): String = when {
    path == home -> "~"
    path.startsWith(home + "/") -> "~" + path.removePrefix(home)
    else -> path
}
