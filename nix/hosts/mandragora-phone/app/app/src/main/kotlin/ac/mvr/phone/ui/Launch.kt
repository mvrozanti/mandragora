package ac.mvr.phone.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import ac.mvr.phone.net.LaunchCommand
import ac.mvr.phone.state.Store
import androidx.lifecycle.compose.collectAsStateWithLifecycle

@Composable
fun LaunchCard(store: Store, onOpen: (String) -> Unit) {
    val commands by store.launch.commands.collectAsStateWithLifecycle()
    val fresh by store.launch.fresh.collectAsStateWithLifecycle()
    HomeCard(
        key = "launch", store = store,
        header = { expanded, onToggle ->
            CardHeader(
                "launch",
                if (fresh) "${commands.size} commands" else "waiting for the desktop",
                expanded,
                onToggle,
            ) { onOpen("launch") }
        },
    ) {
        Text(
            "launch anything on the desktop — apps, scripts, power",
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.outline,
            maxLines = 2,
            overflow = TextOverflow.Ellipsis,
        )
    }
}

@Composable
fun LaunchScreen(store: Store, onCollapse: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val reachable by store.reachable.collectAsStateWithLifecycle()
    val commands by store.launch.commands.collectAsStateWithLifecycle()
    val fresh by store.launch.fresh.collectAsStateWithLifecycle()
    val launching by store.launch.launching.collectAsStateWithLifecycle()
    var query by rememberSaveable { mutableStateOf("") }
    val focus = remember { FocusRequester() }

    LaunchedEffect(Unit) {
        runCatching { focus.requestFocus() }
        runCatching { store.launch.refresh() }
    }

    val term = query.trim()
    val filtered = remember(commands, term) {
        if (term.isEmpty()) commands else commands.filter {
            it.name.contains(term, ignoreCase = true) || it.id.contains(term, ignoreCase = true)
        }
    }

    Column(modifier = Modifier.fillMaxSize()) {
        ScreenHeader("launch", reachable, onCollapse)
        OutlinedTextField(
            value = query,
            onValueChange = { query = it },
            placeholder = { Text("app, script, or command…", style = MaterialTheme.typography.bodyLarge) },
            leadingIcon = { Icon(Icons.Filled.Search, null, tint = scheme.outline) },
            trailingIcon = {
                if (query.isNotEmpty()) {
                    Icon(Icons.Filled.Close, "clear", tint = scheme.outline, modifier = Modifier.clickable { query = "" })
                }
            },
            singleLine = true,
            textStyle = MaterialTheme.typography.bodyLarge,
            shape = RoundedCornerShape(24.dp),
            keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
            colors = OutlinedTextFieldDefaults.colors(
                focusedBorderColor = scheme.primary,
                unfocusedBorderColor = scheme.outlineVariant,
                focusedContainerColor = scheme.surface,
                unfocusedContainerColor = scheme.surface,
            ),
            modifier = Modifier.fillMaxWidth().padding(horizontal = 14.dp).focusRequester(focus),
        )
        if (commands.isEmpty()) {
            Box(modifier = Modifier.weight(1f).fillMaxWidth().padding(18.dp), contentAlignment = Alignment.TopStart) {
                Label(if (fresh) "no commands" else "waiting for the desktop")
            }
        } else {
            LazyColumn(modifier = Modifier.weight(1f).fillMaxWidth(), contentPadding = PaddingValues(bottom = 12.dp)) {
                items(filtered, key = { it.id }) { command ->
                    LaunchRow(command, launching == command.id) { store.launch.launch(command) }
                }
            }
        }
        Notice(store, Modifier.padding(horizontal = 14.dp, vertical = 10.dp))
    }
}

@Composable
private fun LaunchRow(command: LaunchCommand, busy: Boolean, onLaunch: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val group = command.id.substringBefore(':', command.id)
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .clickable(enabled = !busy, onClick = onLaunch)
            .padding(horizontal = 18.dp, vertical = 9.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Column(modifier = Modifier.weight(1f)) {
            Text(
                command.name.ifBlank { command.id },
                style = MaterialTheme.typography.bodyLarge,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
            Text(
                if (busy) "launching…" else group,
                style = MaterialTheme.typography.bodyMedium,
                color = if (busy) scheme.primary else scheme.outline,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
            )
        }
    }
}
