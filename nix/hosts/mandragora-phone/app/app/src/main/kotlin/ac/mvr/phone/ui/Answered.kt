package ac.mvr.phone.ui

import ac.mvr.phone.logic.Answered
import ac.mvr.phone.logic.choiceOf
import ac.mvr.phone.logic.correction
import ac.mvr.phone.logic.toggled
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp

private fun answerLine(answered: Answered, picks: List<List<String>>): String =
    answered.questions.indices.mapNotNull { index ->
        val picked = picks.getOrElse(index) { emptyList() }.joinToString(", ") { choiceOf(it).label }.ifEmpty { null }
        val header = answered.questions[index].header
        picked?.let { if (header.isBlank()) it else "$header: $it" }
    }.joinToString(" · ").ifEmpty { answered.questions.first().question }

@Composable
private fun AnsweredLine(text: String, onOpen: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    Row(
        modifier = Modifier.fillMaxWidth().clip(RoundedCornerShape(10.dp)).clickable(onClick = onOpen).padding(horizontal = 2.dp, vertical = 3.dp),
        horizontalArrangement = Arrangement.spacedBy(6.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        Text("answered", style = Trail, fontWeight = FontWeight.Medium, color = scheme.onSurfaceVariant)
        Text(text, style = Trail, color = scheme.onSurface, maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f, fill = false))
        Text("change", style = Trail, fontWeight = FontWeight.Medium, color = scheme.primary)
    }
}

// The agent already has the first answer, so picking again sends it a correction rather than rewriting history.
@Composable
fun AnsweredCard(answered: Answered, key: String, onRedo: (String) -> Unit) {
    val scheme = MaterialTheme.colorScheme
    var open by remember(key) { mutableStateOf(false) }
    var told by remember(key) { mutableStateOf(answered.picks) }
    var picks by remember(key) { mutableStateOf(answered.picks) }
    val single = answered.questions.size == 1 && !answered.questions[0].multiple
    val asked = answered.questions.map { it.question }
    fun send(next: List<List<String>>) {
        correction(asked, told, next)?.let { onRedo(it) }
        told = next
        picks = next
        open = false
    }
    if (!open) {
        AnsweredLine(answerLine(answered, told)) { open = true }
        return
    }
    ChoiceCard {
        Label("you answered · pick again to correct it", color = scheme.primary)
        answered.questions.forEachIndexed { index, question ->
            val now = picks.getOrElse(index) { emptyList() }
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                if (question.header.isNotBlank()) Label(question.header, color = scheme.tertiary)
                Text(question.question, style = MaterialTheme.typography.titleMedium, color = scheme.onSurface)
                question.options.forEach { option ->
                    val choice = choiceOf(option.label)
                    ChoiceRow(choice.label, option.description, leadOf(false, question.multiple, option.label in now), choice.recommended) {
                        val next = picks.mapIndexed { at, held -> if (at == index) toggled(now, option.label, question.multiple) else held }
                        if (single) send(next) else picks = next
                    }
                }
                now.filter { pick -> question.options.none { it.label == pick } }.forEach { own -> Label("your own answer · $own") }
            }
        }
        Actions {
            Quiet("close") { picks = told; open = false }
            if (!single) Forward("send correction", enabled = correction(asked, told, picks) != null) { send(picks) }
        }
    }
}
