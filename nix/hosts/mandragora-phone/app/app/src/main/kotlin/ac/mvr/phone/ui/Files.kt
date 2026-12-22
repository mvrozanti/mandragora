package ac.mvr.phone.ui

import ac.mvr.phone.logic.arranged
import ac.mvr.phone.logic.crumbs
import ac.mvr.phone.logic.folderName
import ac.mvr.phone.logic.hiddenCount
import ac.mvr.phone.logic.placeOf
import ac.mvr.phone.logic.places
import ac.mvr.phone.logic.visible
import ac.mvr.phone.net.DeskFolder
import ac.mvr.phone.state.Found
import ac.mvr.phone.state.Scroll
import ac.mvr.phone.state.Store
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.ChevronRight
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.lifecycle.compose.collectAsStateWithLifecycle

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun FilesCard(store: Store, onOpen: (String) -> Unit) {
    val home by store.files.home.collectAsStateWithLifecycle()
    val reachable by store.reachable.collectAsStateWithLifecycle()
    val scheme = MaterialTheme.colorScheme
    LaunchedEffect(reachable) { if (reachable) runCatching { store.files.refreshHome() } }
    fun go(path: String) {
        store.files.start(path)
        onOpen("files")
    }
    HomeCard(
        key = "files",
        store = store,
        header = { expanded, onToggle -> CardHeader("files", "on the desktop", expanded, onToggle) { go("") } },
    ) {
        val listed = home
        if (listed == null) Label("waiting for the desktop")
        else FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
            places(listed.entries).forEach { place -> Chip(place.name, scheme.surfaceContainerHigh, scheme.onSurface) { go(place.path) } }
        }
    }
}

@Composable
fun FilesScreen(store: Store, onCollapse: () -> Unit) {
    val files = store.files
    val reachable by store.reachable.collectAsStateWithLifecycle()
    val path by files.path.collectAsStateWithLifecycle()
    val folder by files.folder.collectAsStateWithLifecycle()
    val known by files.home.collectAsStateWithLifecycle()
    val focus = LocalFocusManager.current
    val error by files.error.collectAsStateWithLifecycle()
    val query by files.query.collectAsStateWithLifecycle()
    val found by files.found.collectAsStateWithLifecycle()
    LaunchedEffect(Unit) { files.refresh() }
    LaunchedEffect(path) { focus.clearFocus() }
    BackHandler { if (!files.back()) onCollapse() }
    Column(Modifier.fillMaxSize()) {
        ScreenHeader("files", reachable, onCollapse)
        Banner(reachable)
        Box(Modifier.weight(1f).fillMaxWidth()) {
            val hits = found
            if (query.isNotBlank()) FoundList(store, hits)
            else key(folder?.path ?: path) { FolderList(store, folder, error) }
        }
        Notice(store, Modifier.padding(horizontal = 14.dp, vertical = 6.dp))
        val home = (folder ?: known)?.home.orEmpty()
        PathRow(store, path.ifEmpty { home }, home)
        SearchField(query, "search in ${folderName(path.ifEmpty { home }, home)}", reachable, files::search)
    }
}

@Composable
private fun FolderList(store: Store, folder: DeskFolder?, error: String?) {
    val files = store.files
    val newest by store.prefs.filesNewest.collectAsStateWithLifecycle()
    val showHidden by files.showHidden.collectAsStateWithLifecycle()
    val entries = folder?.entries.orEmpty()
    val shown = remember(entries, newest, showHidden) { arranged(visible(entries, showHidden), newest) }
    val hidden = remember(entries) { hiddenCount(entries) }
    val kept = folder?.let { files.scrolls[it.path] }
    val list = rememberLazyListState(kept?.index ?: 0, kept?.offset ?: 0)
    DisposableEffect(folder?.path) {
        onDispose { folder?.let { files.scrolls[it.path] = Scroll(list.firstVisibleItemIndex, list.firstVisibleItemScrollOffset) } }
    }
    LazyColumn(Modifier.fillMaxSize(), state = list, contentPadding = PaddingValues(horizontal = 8.dp, vertical = 4.dp)) {
        if (error != null) line("error", error, isError = true)
        if (folder == null && error == null) line("wait", "opening…")
        if (folder != null && entries.isEmpty()) line("empty", "nothing in this folder")
        rows(store, shown) { "" }
        if (folder != null && folder.total > entries.size) line("cut", "only the first ${entries.size} of ${folder.total}; search finds the rest")
        if (hidden > 0) item(key = "hidden") {
            Text(
                if (showHidden) "hide the $hidden hidden" else "show $hidden hidden",
                style = MaterialTheme.typography.labelLarge,
                color = MaterialTheme.colorScheme.primary,
                modifier = Modifier.clip(RoundedCornerShape(12.dp)).clickable { files.showHidden.value = !showHidden }.padding(horizontal = 12.dp, vertical = 14.dp),
            )
        }
    }
}

@Composable
private fun FoundList(store: Store, found: Found?) {
    LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(horizontal = 8.dp, vertical = 4.dp)) {
        if (found == null) {
            line("wait", "searching…")
            return@LazyColumn
        }
        val folder = found.folder
        if (folder.entries.isEmpty()) line("none", "nothing named \"${found.query}\" in here")
        rows(store, folder.entries) { placeOf(it.path, folder.path, folder.home) }
        if (folder.total > folder.entries.size) line("cut", "too many to show them all; type more of the name")
    }
}

@Composable
private fun PathRow(store: Store, path: String, home: String) {
    val scheme = MaterialTheme.colorScheme
    val newest by store.prefs.filesNewest.collectAsStateWithLifecycle()
    val scroll = rememberScrollState()
    val line = crumbs(path, home)
    LaunchedEffect(path, scroll.maxValue) { scroll.scrollTo(scroll.maxValue) }
    Row(Modifier.fillMaxWidth().padding(start = 10.dp, end = 12.dp), verticalAlignment = Alignment.CenterVertically) {
        Row(Modifier.weight(1f).horizontalScroll(scroll), verticalAlignment = Alignment.CenterVertically) {
            line.forEachIndexed { at, crumb ->
                if (at > 0) Icon(Icons.Filled.ChevronRight, null, tint = scheme.outline, modifier = Modifier.size(16.dp))
                Text(
                    crumb.name,
                    style = MaterialTheme.typography.labelLarge,
                    color = if (at == line.lastIndex) scheme.onSurface else scheme.primary,
                    maxLines = 1,
                    modifier = Modifier.clip(RoundedCornerShape(10.dp)).clickable { store.files.open(crumb.path) }.padding(horizontal = 6.dp, vertical = 12.dp),
                )
            }
        }
        Chip(if (newest) "newest" else "a–z", scheme.surfaceContainerHigh, scheme.onSurface) { store.prefs.setFilesNewest(!newest) }
    }
}

@Composable
private fun SearchField(query: String, hint: String, enabled: Boolean, onChange: (String) -> Unit) {
    val scheme = MaterialTheme.colorScheme
    val focus = LocalFocusManager.current
    OutlinedTextField(
        value = query,
        onValueChange = onChange,
        enabled = enabled,
        singleLine = true,
        placeholder = { Text(hint, maxLines = 1, overflow = TextOverflow.Ellipsis) },
        leadingIcon = { Icon(Icons.Filled.Search, null, tint = scheme.outline) },
        trailingIcon = {
            if (query.isNotEmpty()) IconButton(onClick = { onChange("") }) { Icon(Icons.Filled.Close, "clear the search", tint = scheme.outline) }
        },
        keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
        keyboardActions = KeyboardActions(onSearch = { focus.clearFocus() }),
        shape = RoundedCornerShape(18.dp),
        textStyle = MaterialTheme.typography.bodyMedium,
        colors = OutlinedTextFieldDefaults.colors(focusedBorderColor = scheme.primary, unfocusedBorderColor = scheme.outlineVariant),
        modifier = Modifier.fillMaxWidth().padding(start = 12.dp, end = 12.dp, top = 2.dp, bottom = 10.dp),
    )
}
