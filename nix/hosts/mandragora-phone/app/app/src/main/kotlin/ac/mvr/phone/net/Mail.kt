package ac.mvr.phone.net

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json

const val MAIL_INBOX = "INBOX"
const val MAIL_TRASH = "Deleted"

@Serializable
data class MailFolder(val name: String = "", val unread: Int = 0)

@Serializable
data class MailMessage(
    val id: String = "",
    val from: String = "",
    val subject: String = "",
    val date: Double = 0.0,
    val unread: Boolean = false,
)

@Serializable
data class MailState(
    val folder: String = MAIL_INBOX,
    val folders: List<MailFolder> = emptyList(),
    val unread: Int = 0,
    val messages: List<MailMessage> = emptyList(),
    @SerialName("needs_auth") val needsAuth: Boolean = false,
    @SerialName("synced_at") val syncedAt: Double? = null,
)

@Serializable
data class MailMessageDetail(
    val id: String = "",
    val from: String = "",
    @SerialName("reply_to") val replyTo: String = "",
    val to: String = "",
    val cc: String = "",
    val self: String = "",
    val subject: String = "",
    val date: Double = 0.0,
    val text: String = "",
    val links: List<MailLink> = emptyList(),
    val images: List<MailFile> = emptyList(),
    val files: List<MailFile> = emptyList(),
)

/** The stretch of the text a tap opens [url] from. */
@Serializable
data class MailLink(val start: Int = 0, val end: Int = 0, val url: String = "")

/** A picture or a file the message itself carries; `part` is what fetches it. */
@Serializable
data class MailFile(
    val part: String = "",
    val cid: String = "",
    val type: String = "",
    val name: String = "",
    val disposition: String = "",
)

@Serializable
data class MailRefresh(val started: Boolean = false, @SerialName("needs_auth") val needsAuth: Boolean = false)

private val mailJson = Json(from = json) { coerceInputValues = true }

fun parseMail(text: String): MailState = mailJson.decodeFromString(text)

fun parseMailMessage(text: String): MailMessageDetail = mailJson.decodeFromString(text)
