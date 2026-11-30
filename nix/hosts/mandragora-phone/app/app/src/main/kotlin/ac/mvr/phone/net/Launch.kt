package ac.mvr.phone.net

import kotlinx.serialization.Serializable
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put

@Serializable
data class LaunchCommand(val id: String = "", val name: String = "")

@Serializable
data class LaunchList(val commands: List<LaunchCommand> = emptyList())

class LaunchClient(private val baseUrl: () -> String) {
    suspend fun commands(): LaunchList = json.decodeFromString(Http.get("${baseUrl()}/api/launch"))

    suspend fun launch(id: String) {
        Http.post("${baseUrl()}/api/launch", buildJsonObject { put("id", id) })
    }
}
