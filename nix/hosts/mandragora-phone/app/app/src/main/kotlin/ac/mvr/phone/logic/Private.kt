package ac.mvr.phone.logic

private const val STATE = "/.local/"

// A plugin that chats in a state folder of its own keeps those sessions out of
// the code lists. One that chats in a project does not take the project's
// sessions with it: that hid running sessions (2026-12-27). While a plugin does
// not answer, what was private before stays private.
fun pluginFolders(plugins: Collection<String>, chats: Map<String, String?>, before: Set<String>): Set<String> {
    val own = chats.values.filterNotNull().filter { STATE in it }.toSet()
    return if (chats.keys.containsAll(plugins)) own else own + before
}

fun privateFolder(directory: String, hidden: Set<String>): Boolean {
    val dir = directory.trimEnd('/')
    return hidden.map { it.trimEnd('/') }.any { it.isNotEmpty() && (dir == it || dir.startsWith("$it/")) }
}
