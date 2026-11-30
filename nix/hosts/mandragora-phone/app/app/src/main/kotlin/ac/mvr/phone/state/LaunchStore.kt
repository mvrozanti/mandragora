package ac.mvr.phone.state

import ac.mvr.phone.net.LaunchClient
import ac.mvr.phone.net.LaunchCommand
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow

class LaunchStore(private val store: Store) {
    private val client = LaunchClient { store.desktopUrl({ it.ask }, 6689) }

    private val commandsFlow = MutableStateFlow<List<LaunchCommand>>(emptyList())
    val commands: StateFlow<List<LaunchCommand>> = commandsFlow

    private val freshFlow = MutableStateFlow(false)
    val fresh: StateFlow<Boolean> = freshFlow

    private val launchingFlow = MutableStateFlow<String?>(null)
    val launching: StateFlow<String?> = launchingFlow

    suspend fun refresh() {
        val got = runCatching { client.commands() }.onFailure { freshFlow.value = false }.getOrNull()
        if (got != null) {
            freshFlow.value = true
            commandsFlow.value = got.commands
        }
    }

    fun launch(command: LaunchCommand) {
        val id = command.id
        if (id.isBlank()) return
        store.act {
            launchingFlow.value = id
            runCatching { readable { client.launch(id) } }
            launchingFlow.value = null
        }
    }
}
