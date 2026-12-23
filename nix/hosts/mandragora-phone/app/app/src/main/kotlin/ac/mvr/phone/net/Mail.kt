package ac.mvr.phone.net

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json

@Serializable
data class MailFolder(val name: String = "", val unread: Int = 0)

@Serializable
data class MailMessage(
    val id: String = "",
    val folder: String = "",
    val from: String = "",
    val subject: String = "",
    val date: Double = 0.0,
    val unread: Boolean = false,
)

@Serializable
data class MailState(
    val folders: List<MailFolder> = emptyList(),
    val unread: Int = 0,
    val messages: List<MailMessage> = emptyList(),
    @SerialName("needs_auth") val needsAuth: Boolean = false,
    @SerialName("synced_at") val syncedAt: Double? = null,
    val error: String? = null,
)

@Serializable
data class MailMessageDetail(
    val id: String = "",
    val folder: String = "",
    val from: String = "",
    val to: String = "",
    val subject: String = "",
    val date: Double = 0.0,
    val text: String = "",
    val error: String? = null,
)

@Serializable
data class MailSendResult(val sent: Boolean = false, val error: String? = null)

private val mailJson = Json(from = json) { coerceInputValues = true }

fun parseMail(text: String): MailState = mailJson.decodeFromString(text)

fun parseMailMessage(text: String): MailMessageDetail = mailJson.decodeFromString(text)
