package ac.mvr.phone.state

import ac.mvr.phone.net.BluetoothState
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import java.io.IOException

class BluetoothStore(private val store: Store) {
    private val stateFlow = MutableStateFlow<BluetoothState?>(null)
    val state: StateFlow<BluetoothState?> = stateFlow

    suspend fun refresh() {
        try {
            stateFlow.value = store.bridge.bluetoothState()
        } catch (err: CancellationException) {
            throw err
        } catch (err: IOException) {
            stateFlow.value = null
            throw err
        }
    }

    fun set(on: Boolean) = store.act {
        val result = try {
            store.bridge.bluetooth(on)
        } catch (err: IOException) {
            throw IllegalStateException(Regex("\"error\":\\s*\"([^\"]+)\"").find(err.message ?: "")?.groupValues?.get(1) ?: err.message, err)
        }
        stateFlow.value = result
    }

    fun toggle() {
        val current = stateFlow.value?.on ?: return
        set(!current)
    }
}
