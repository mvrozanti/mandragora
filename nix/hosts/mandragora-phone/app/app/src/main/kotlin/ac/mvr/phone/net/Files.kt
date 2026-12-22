package ac.mvr.phone.net

import kotlinx.serialization.Serializable

@Serializable
data class DeskFile(
    val name: String = "",
    val path: String = "",
    val dir: Boolean = false,
    val size: Long = 0,
    val mtime: Long = 0,
    val broken: Boolean = false,
)

@Serializable
data class DeskFolder(
    val path: String = "",
    val parent: String? = null,
    val home: String = "",
    val total: Int = 0,
    val entries: List<DeskFile> = emptyList(),
)
