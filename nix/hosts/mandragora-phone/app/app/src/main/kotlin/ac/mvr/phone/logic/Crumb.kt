package ac.mvr.phone.logic

data class Crumb(val name: String, val path: String)

/** The folders from the top down to [path]; home counts as a top of its own, so its parents only show when browsing outside it. */
fun crumbs(path: String, home: String): List<Crumb> {
    val inside = home.isNotEmpty() && (path == home || path.startsWith("$home/"))
    val top = if (inside) Crumb("home", home) else Crumb("/", "/")
    val rest = path.removePrefix(if (inside) home else "/").split('/').filter { it.isNotEmpty() }
    return rest.fold(listOf(top)) { line, name -> line + Crumb(name, line.last().path.trimEnd('/') + "/" + name) }
}

fun folderName(path: String, home: String): String = crumbs(path, home).last().name
