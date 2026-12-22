package ac.mvr.phone.logic

import ac.mvr.phone.net.DeskFile
import java.time.Instant

/** Folders first; by name as the desktop sent them, or the last changed first. */
fun arranged(entries: List<DeskFile>, newest: Boolean): List<DeskFile> =
    if (newest) entries.sortedWith(compareByDescending<DeskFile> { it.dir }.thenByDescending { it.mtime })
    else entries.sortedByDescending { it.dir }

fun hiddenCount(entries: List<DeskFile>): Int = entries.count { it.name.startsWith(".") }

fun visible(entries: List<DeskFile>, showHidden: Boolean): List<DeskFile> =
    if (showHidden) entries else entries.filterNot { it.name.startsWith(".") }

fun fileCaption(file: DeskFile, nowMs: Long): String = when {
    file.broken -> "broken link"
    else -> listOf(if (file.dir) "" else sizeLabel(file.size), agoLabel(Instant.ofEpochSecond(file.mtime).toString(), nowMs))
        .filter { it.isNotEmpty() }.joinToString(" · ")
}

/** Where a found file is, seen from the folder the search started in; empty when it is right there. */
fun placeOf(path: String, from: String, home: String): String {
    val folder = path.substringBeforeLast('/', "")
    return when {
        folder == from -> ""
        folder.startsWith(from.trimEnd('/') + "/") -> folder.removePrefix(from.trimEnd('/') + "/")
        else -> tilde(folder, home)
    }
}

private val PLACES = listOf("Downloads", "Documents", "Pictures", "Videos", "Music", "Desktop", "Projects")

/** The everyday folders home really has, in a fixed order. */
fun places(home: List<DeskFile>): List<DeskFile> = PLACES.mapNotNull { name -> home.firstOrNull { it.dir && it.name == name } }
