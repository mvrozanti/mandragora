package ac.mvr.phone.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Settings
import androidx.compose.material3.Icon
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.unit.dp
import ac.mvr.phone.state.Store
import androidx.lifecycle.compose.collectAsStateWithLifecycle

@Composable
fun HomeScreen(store: Store, onOpen: (String) -> Unit) {
    val reachable by store.reachable.collectAsStateWithLifecycle()
    val order by store.prefs.cardOrder.collectAsStateWithLifecycle()
    val disabled by store.prefs.disabledCards.collectAsStateWithLifecycle()
    Column(modifier = Modifier.fillMaxSize()) {
        Row(
            modifier = Modifier.fillMaxWidth().padding(horizontal = 18.dp, vertical = 12.dp),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text("mandragora", style = MaterialTheme.typography.titleLarge)
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp), verticalAlignment = Alignment.CenterVertically) {
                Reachability(reachable)
                Icon(
                    Icons.Filled.Settings,
                    "settings",
                    tint = MaterialTheme.colorScheme.outline,
                    modifier = Modifier.size(20.dp).clip(CircleShape).clickable { onOpen("settings") },
                )
            }
        }
        Column(
            modifier = Modifier.weight(1f).fillMaxWidth().verticalScroll(rememberScrollState()).padding(horizontal = 14.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            UpdateCard(store)
            AuditLine(store, onOpen)
            order.filter { it !in disabled }.forEach { card -> CardFor(store, card, onOpen) }
        }
        Notice(store, Modifier.padding(horizontal = 14.dp, vertical = 10.dp))
    }
}

private val CARD_VIEWS: Map<String, @Composable (Store, (String) -> Unit) -> Unit> = mapOf(
    "music" to { store, onOpen -> MusicCard(store, onOpen) },
    "money" to { store, onOpen -> MoneyCard(store, onOpen) },
    "hub" to { store, onOpen -> HubCard(store, onOpen) },
    "code" to { store, onOpen -> CodeCard(store, onOpen) },
    "panic" to { store, onOpen -> PanicCard(store, onOpen) },
    "gpu" to { store, onOpen -> GpuCard(store, onOpen) },
    "metrics" to { store, onOpen -> MetricsCard(store, onOpen) },
    "power" to { store, _ -> PowerCard(store) },
    "bluetooth" to { store, _ -> BluetoothCard(store) },
    "mic" to { store, _ -> MicrophoneCard(store) },
    "inbox" to { store, onOpen -> InboxCard(store, onOpen) },
    "mail" to { store, onOpen -> MailCard(store, onOpen) },
    "voice" to { store, onOpen -> VoiceCard(store, onOpen) },
    "watch" to { store, onOpen -> WatchCard(store, onOpen) },
    "share" to { store, onOpen -> ShareCard(store, onOpen) },
    "files" to { store, onOpen -> FilesCard(store, onOpen) },
    "clipboard" to { store, onOpen -> ClipboardCard(store, onOpen) },
    "ask" to { store, onOpen -> AskCard(store, onOpen) },
    "launch" to { store, onOpen -> LaunchCard(store, onOpen) },
    "plugin" to { store, onOpen -> PluginCard(store, onOpen) },
)

@Composable
private fun CardFor(store: Store, card: String, onOpen: (String) -> Unit) {
    CARD_VIEWS[card]?.invoke(store, onOpen)
}
