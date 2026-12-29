package ac.mvr.phone.ui

import ac.mvr.phone.logic.mailSpans
import ac.mvr.phone.net.MailMessageDetail
import ac.mvr.phone.state.Store
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.text.LinkAnnotation
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.TextLinkStyles
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.text.withLink
import java.io.IOException

/** The words of a mail, its links underlined; a tap opens one in whatever the phone opens links with. */
@Composable
fun MailText(store: Store, message: MailMessageDetail) {
    val phone = LocalUriHandler.current
    val color = MaterialTheme.colorScheme.primary
    val body = remember(message, color, phone) {
        val look = TextLinkStyles(SpanStyle(color = color, textDecoration = TextDecoration.Underline))
        buildAnnotatedString {
            for (span in mailSpans(message.text, message.links)) {
                val url = span.url
                if (url == null) {
                    append(span.text)
                } else {
                    val open = LinkAnnotation.Url(url, look) { runCatching { phone.openUri(url) }.onFailure { store.report(IOException("nothing on the phone opens this link")) } }
                    withLink(open) { append(span.text) }
                }
            }
        }
    }
    Text(body, style = MaterialTheme.typography.bodyLarge)
}
