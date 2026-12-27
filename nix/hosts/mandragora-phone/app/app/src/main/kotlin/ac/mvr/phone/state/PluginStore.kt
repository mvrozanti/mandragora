package ac.mvr.phone.state

import ac.mvr.phone.logic.pluginFolders
import ac.mvr.phone.net.PluginClient
import ac.mvr.phone.net.PluginEntry
import ac.mvr.phone.net.PluginManifest
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow

class PluginStore(private val store: Store) {
    private val client = PluginClient { store.desktopIp }

    private val entriesFlow = MutableStateFlow<List<PluginEntry>>(emptyList())
    val entries: StateFlow<List<PluginEntry>> = entriesFlow

    private val manifestsFlow = MutableStateFlow<Map<String, PluginManifest>>(emptyMap())
    val manifests: StateFlow<Map<String, PluginManifest>> = manifestsFlow

    suspend fun refresh() {
        val entries = readable { client.registry() }
        entriesFlow.value = entries
        val manifests = mutableMapOf<String, PluginManifest>()
        for (entry in entries) {
            runCatching { readable { client.manifest(entry.port) } }.getOrNull()?.let { manifests[entry.name] = it }
        }
        manifestsFlow.value = manifests
        store.prefs.pluginFolders = pluginFolders(entries.map { it.name }, manifests.mapValues { it.value.chat?.directory }, store.prefs.pluginFolders)
    }

    suspend fun enter(name: String): Boolean {
        val entry = entriesFlow.value.find { it.name == name }
        val chat = entry?.let { manifestsFlow.value[it.name]?.chat }
        if (chat == null) return false
        store.code.openIn(chat.backend, chat.directory)
        return true
    }
}
