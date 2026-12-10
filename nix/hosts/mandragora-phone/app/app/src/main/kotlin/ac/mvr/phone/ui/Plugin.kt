package ac.mvr.phone.ui

import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ExpandMore
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.rotate
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import ac.mvr.phone.net.PluginApp
import ac.mvr.phone.state.Store
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import kotlinx.coroutines.launch

private const val UNNAMED = "plugin"

@Composable
fun PluginCard(store: Store, onOpen: (String) -> Unit) {
    val entries by store.plugin.entries.collectAsStateWithLifecycle()
    val manifests by store.plugin.manifests.collectAsStateWithLifecycle()
    val subtitle = if (entries.isEmpty()) {
        "waiting for the desktop"
    } else {
        entries.joinToString(" · ") { manifests[it.name]?.title ?: it.name }
    }
    HomeCard(
        key = "plugin", store = store,
        header = { expanded, onToggle -> CardHeader(UNNAMED, subtitle, expanded, onToggle) { onOpen("plugin") } },
    ) {
        Text(
            "open the apps",
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.outline,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis,
        )
    }
}

private fun appUrl(store: Store, app: PluginApp): String {
    val raw = app.url.trim()
    if (raw.startsWith("http://") || raw.startsWith("https://")) return raw
    val port = if (app.port != 0) app.port else 6691
    val path = if (raw.isEmpty() || raw.startsWith("/")) raw else "/$raw"
    return "http://${store.desktopIp}:$port$path"
}

private fun openApp(context: Context, store: Store, app: PluginApp) {
    try {
        context.startActivity(
            Intent(Intent.ACTION_VIEW, Uri.parse(appUrl(store, app))).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
        )
    } catch (err: ActivityNotFoundException) {
        store.report(IllegalStateException("no browser on this phone", err))
    }
}

@Composable
fun PluginScreen(store: Store, onReady: () -> Unit, onCollapse: () -> Unit) {
    val reachable by store.reachable.collectAsStateWithLifecycle()
    val entries by store.plugin.entries.collectAsStateWithLifecycle()
    val manifests by store.plugin.manifests.collectAsStateWithLifecycle()
    val context = LocalContext.current
    var failure by remember { mutableStateOf<String?>(null) }
    var expanded by remember { mutableStateOf<Set<String>>(emptySet()) }

    LaunchedEffect(Unit) {
        runCatching { store.plugin.refresh() }
    }

    Column(modifier = Modifier.fillMaxSize()) {
        ScreenHeader(UNNAMED, reachable, onCollapse)
        Banner(reachable)
        if (entries.isEmpty()) {
            Column(modifier = Modifier.padding(18.dp)) {
                Label(failure ?: "waiting for the desktop")
            }
        } else {
            LazyColumn(modifier = Modifier.weight(1f).fillMaxWidth(), contentPadding = PaddingValues(bottom = 12.dp)) {
                for (entry in entries) {
                    val manifest = manifests[entry.name]
                    val open = entry.name in expanded
                    item(key = "header:${entry.name}") {
                        PluginHeader(
                            title = manifest?.title ?: entry.name,
                            subtitle = manifest?.subtitle.orEmpty(),
                            expanded = open,
                            onClick = { expanded = if (open) expanded - entry.name else expanded + entry.name },
                        )
                    }
                    if (open) {
                        if (manifest?.chat != null) {
                            item(key = "conversation:${entry.name}") {
                                PluginRow("open the conversation", "a Claude Code session in this folder") {
                                    failure = null
                                    store.scope.launch {
                                        runCatching { store.plugin.enter(entry.name) }
                                            .onSuccess { opened -> if (opened) onReady() else failure = "this plugin has no conversation" }
                                            .onFailure { failure = it.message ?: "the desktop did not answer" }
                                    }
                                }
                            }
                        }
                        items(manifest?.apps.orEmpty(), key = { "${entry.name}:${it.title}" }) { app ->
                            PluginRow(app.title.ifBlank { "app" }, "open in the browser") { openApp(context, store, app) }
                        }
                    }
                }
                failure?.let {
                    item(key = "failure") { Label(it, modifier = Modifier.padding(18.dp)) }
                }
            }
        }
    }
}

@Composable
private fun PluginHeader(title: String, subtitle: String, expanded: Boolean, onClick: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clickable(onClick = onClick)
            .padding(horizontal = 18.dp, vertical = 12.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Column(modifier = Modifier.weight(1f)) {
            Text(title, style = MaterialTheme.typography.titleMedium)
            if (subtitle.isNotBlank()) {
                Text(
                    subtitle,
                    style = MaterialTheme.typography.bodyMedium,
                    color = scheme.outline,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                )
            }
        }
        Icon(
            Icons.Filled.ExpandMore,
            contentDescription = if (expanded) "collapse" else "expand",
            tint = scheme.outline,
            modifier = Modifier.rotate(if (expanded) 180f else 0f),
        )
    }
}

@Composable
private fun PluginRow(title: String, subtitle: String, onClick: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clickable(onClick = onClick)
            .padding(horizontal = 18.dp, vertical = 9.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Column(modifier = Modifier.weight(1f)) {
            Text(
                title,
                style = MaterialTheme.typography.bodyLarge,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
            Text(
                subtitle,
                style = MaterialTheme.typography.bodyMedium,
                color = scheme.outline,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
        }
    }
}
