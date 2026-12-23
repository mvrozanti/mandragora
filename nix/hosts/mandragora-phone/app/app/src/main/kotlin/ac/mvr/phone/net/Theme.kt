package ac.mvr.phone.net

import kotlinx.serialization.Serializable
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.contentOrNull

@Serializable
data class Palette(
    val surface: String = "#131313",
    val surfaceContainerLow: String = "#1b1b1b",
    val surfaceContainer: String = "#1f1f1f",
    val surfaceContainerHigh: String = "#2a2a2a",
    val onSurface: String = "#e2e2e2",
    val onSurfaceVariant: String = "#c6c6c6",
    val outline: String = "#909090",
    val outlineVariant: String = "#474747",
    val primary: String = "#c5c5c5",
    val onPrimary: String = "#2e2e2e",
    val primaryContainer: String = "#444444",
    val secondary: String = "#c6c6c6",
    val tertiary: String = "#c5c5c5",
    val live: Boolean = false,
)

class ThemeClient(private val baseUrl: () -> String) {
    suspend fun palette(): Palette {
        val obj = Http.obj(Http.get("${baseUrl()}/api/theme?colors=1"))
        fun pick(key: String, fallback: String): String {
            val value = obj[key]?.jsonPrimitive?.contentOrNull ?: return fallback
            return if (Regex("^#[0-9a-fA-F]{6,8}$").matches(value)) value else fallback
        }
        val base = Palette()
        return Palette(
            surface = pick("surface", base.surface),
            surfaceContainerLow = pick("surface_container_low", base.surfaceContainerLow),
            surfaceContainer = pick("surface_container", base.surfaceContainer),
            surfaceContainerHigh = pick("surface_container_high", base.surfaceContainerHigh),
            onSurface = pick("on_surface", base.onSurface),
            onSurfaceVariant = pick("on_surface_variant", base.onSurfaceVariant),
            outline = pick("outline", base.outline),
            outlineVariant = pick("outline_variant", base.outlineVariant),
            primary = pick("primary", base.primary),
            onPrimary = pick("on_primary", base.onPrimary),
            primaryContainer = pick("primary_container", base.primaryContainer),
            secondary = pick("secondary", base.secondary),
            tertiary = pick("tertiary", base.tertiary),
            live = true,
        )
    }
}

fun parsePalette(text: String): Palette = runCatching { json.decodeFromString<Palette>(text) }.getOrDefault(Palette())
