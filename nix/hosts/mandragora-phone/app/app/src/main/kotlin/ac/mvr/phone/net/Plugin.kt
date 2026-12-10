package ac.mvr.phone.net

import kotlinx.serialization.Serializable

@Serializable
data class PluginChat(val backend: String = "claude", val directory: String)

@Serializable
data class PluginApp(val title: String = "", val url: String = "", val port: Int = 0)

@Serializable
data class PluginEntry(val name: String = "", val port: Int = 0)

@Serializable
data class PluginManifest(
    val title: String = "plugin",
    val subtitle: String = "",
    val chat: PluginChat? = null,
    val apps: List<PluginApp> = emptyList(),
)

class PluginClient(private val desktopIp: () -> String) {
    suspend fun registry(): List<PluginEntry> =
        json.decodeFromString(Http.get("http://${desktopIp()}:$REGISTRY_PORT/api/plugins"))

    suspend fun manifest(port: Int): PluginManifest =
        json.decodeFromString(Http.get("http://${desktopIp()}:$port/api/plugin/manifest"))

    companion object {
        const val REGISTRY_PORT = 6690
    }
}
