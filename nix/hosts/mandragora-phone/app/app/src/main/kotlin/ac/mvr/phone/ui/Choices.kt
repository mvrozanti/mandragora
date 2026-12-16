package ac.mvr.phone.ui

import ac.mvr.phone.logic.OWN_ANSWER
import ac.mvr.phone.logic.choiceOf
import ac.mvr.phone.logic.complete
import ac.mvr.phone.logic.nextLabel
import ac.mvr.phone.logic.ownAnswerSeed
import ac.mvr.phone.logic.submitKey
import ac.mvr.phone.logic.stepLabel
import ac.mvr.phone.logic.toggled
import ac.mvr.phone.logic.unsavedRow
import ac.mvr.phone.logic.withOwn
import ac.mvr.phone.net.QuestionAsk
import ac.mvr.phone.net.QuestionInfo
import ac.mvr.phone.net.ScreenAsk
import ac.mvr.phone.net.ScreenOption
import ac.mvr.phone.net.ScreenStep
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.ChevronLeft
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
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
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextRange
import androidx.compose.ui.text.input.TextFieldValue
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp

private const val CONTEXT_LINES = 12

@Composable
private fun Steps(steps: List<ScreenStep>, at: Int) {
    val scheme = MaterialTheme.colorScheme
    val scroll = rememberScrollState()
    LaunchedEffect(at, scroll.maxValue) { if (at >= 0 && steps.size > 1) scroll.animateScrollTo(scroll.maxValue * at / (steps.size - 1)) }
    Row(
        modifier = Modifier.fillMaxWidth().horizontalScroll(scroll),
        horizontalArrangement = Arrangement.spacedBy(6.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        steps.forEachIndexed { index, step ->
            val here = index == at
            val shape = RoundedCornerShape(999.dp)
            Row(
                modifier = Modifier
                    .clip(shape)
                    .background(if (here) scheme.secondaryContainer else Color.Transparent)
                    .border(1.dp, if (here) Color.Transparent else scheme.outlineVariant, shape)
                    .padding(horizontal = 10.dp, vertical = 5.dp),
                horizontalArrangement = Arrangement.spacedBy(4.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                if (step.done) Icon(Icons.Filled.Check, null, tint = scheme.primary, modifier = Modifier.size(14.dp))
                Text(
                    stepLabel(step.label, index, steps.size),
                    style = MaterialTheme.typography.labelMedium,
                    color = if (here) scheme.onSecondaryContainer else scheme.onSurfaceVariant,
                )
            }
        }
    }
}

@Composable
private fun Context(text: String, code: Boolean) {
    val scheme = MaterialTheme.colorScheme
    if (!code) {
        Text(text, style = MaterialTheme.typography.bodyMedium, color = scheme.onSurfaceVariant)
        return
    }
    var open by remember(text) { mutableStateOf(false) }
    val long = text.lines().size > CONTEXT_LINES
    Text(
        text,
        style = MaterialTheme.typography.bodySmall.copy(fontFamily = FontFamily.Monospace),
        color = scheme.onSurface,
        maxLines = if (open || !long) Int.MAX_VALUE else CONTEXT_LINES,
        overflow = TextOverflow.Ellipsis,
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(12.dp))
            .background(scheme.surfaceContainer)
            .clickable(enabled = long) { open = !open }
            .padding(10.dp),
    )
}

private fun leadOf(option: ScreenOption): Lead = when {
    option.checked == true -> Lead.CHECKED
    option.picked -> Lead.PICKED
    option.text -> Lead.WRITE
    option.checked == false -> Lead.UNCHECKED
    else -> Lead.NONE
}

internal fun leadOf(single: Boolean, multiple: Boolean, chosen: Boolean): Lead = when {
    single -> Lead.NONE
    multiple -> if (chosen) Lead.CHECKED else Lead.UNCHECKED
    else -> if (chosen) Lead.PICKED else Lead.UNPICKED
}

@Composable
private fun ScreenActions(ask: ScreenAsk, words: Boolean, onMove: (String) -> Unit, onPress: (String) -> Unit) {
    val scheme = MaterialTheme.colorScheme
    Actions {
        ask.options.filter { it.aside }.forEach { aside -> Quiet(aside.label.lowercase()) { onPress(aside.key) } }
        Quiet("cancel") { onPress("escape") }
        if (ask.tabs) {
            val back = ask.step != 0
            IconButton(onClick = { onMove("previous") }, enabled = back) {
                Icon(Icons.Filled.ChevronLeft, "back", tint = if (back) scheme.onSurfaceVariant else scheme.outlineVariant)
            }
            val picked = words || ask.options.any { it.checked == true }
            nextLabel(ask.step, ask.steps.size, straight = ask.solo && picked)?.let { Forward(it) { onMove("next") } }
        } else if (words) {
            Forward("send") { onMove("next") }
        }
        if (ask.review) submitKey(ask.options.filterNot { it.aside }.map { it.key to it.label })?.let { key -> Forward("submit") { onPress(key) } }
    }
}

@Composable
private fun Heading(ask: ScreenAsk) {
    val scheme = MaterialTheme.colorScheme
    val structured = ask.title.isNotBlank()
    if (!structured && ask.waiting.isNotBlank()) Label(ask.waiting, color = scheme.tertiary)
    val context = if (structured) ask.context else ask.body
    val code = !structured || ask.steps.isEmpty()
    if (code && context.isNotBlank()) Context(context, code = true)
    if (structured) Text(ask.title, style = MaterialTheme.typography.titleMedium, color = scheme.onSurface, modifier = Modifier.padding(vertical = 4.dp))
    if (!code && context.isNotBlank()) Context(context, code = false)
}

@Composable
private fun ScreenRow(option: ScreenOption, onTap: () -> Unit) {
    val choice = choiceOf(option.label)
    val detail = if (option.text && option.value.isNotEmpty()) "your own answer · tap to change it" else option.detail
    ChoiceRow(choice.label, detail, leadOf(option), choice.recommended, onTap)
}

@Composable
fun ScreenCard(ask: ScreenAsk, onPress: (key: String, text: String?, then: String?) -> Unit) {
    val scheme = MaterialTheme.colorScheme
    var typing by remember(ask.sessionID, ask.title, ask.context) { mutableStateOf<String?>(null) }
    var said by remember(ask.sessionID, ask.title, ask.context) { mutableStateOf(TextFieldValue("")) }
    val unsaved = unsavedRow(ask.options, typing, said.text, ask.multiple)
    fun send(key: String, then: String?) {
        typing = null
        onPress(key, said.text.trim(), then)
    }
    // A single choice moves on by itself once its answer is in, so only a multiple choice needs the second key.
    fun move(key: String) = if (unsaved != null && (ask.multiple || key == "next")) send(unsaved.key, key.takeIf { ask.multiple }) else onPress(key, null, null)
    fun edit(option: ScreenOption) {
        val seed = ownAnswerSeed(option.value, said.text)
        said = TextFieldValue(seed, TextRange(seed.length))
        typing = option.key
    }
    ChoiceCard {
        if (ask.steps.isNotEmpty()) Steps(ask.steps, ask.step)
        ask.plan?.let { MarkdownText(it, scheme) }
        Heading(ask)
        if (!ask.review) ask.options.filterNot { it.aside }.forEach { option ->
            if (typing == option.key) {
                OwnAnswer(said, clearable = ask.multiple && option.value.isNotEmpty(), onChange = { said = it }) { send(option.key, null) }
            } else {
                ScreenRow(option) { if (option.text) edit(option) else onPress(option.key, null, null) }
            }
        }
        // A lambda, not ::move: references to a local function compare equal across recompositions, and the buttons would keep answering the previous question.
        ScreenActions(ask, words = unsaved != null, onMove = { move(it) }) { onPress(it, null, null) }
    }
}

@Composable
private fun OwnRow(question: QuestionInfo, own: String, onOwn: (String) -> Unit) {
    var typing by remember(question) { mutableStateOf(false) }
    var said by remember(question) { mutableStateOf(TextFieldValue("")) }
    if (typing) {
        OwnAnswer(said, clearable = own.isNotEmpty(), onChange = { said = it; onOwn(it.text) }) { typing = false }
        return
    }
    val lead = if (question.multiple && own.isNotEmpty()) Lead.CHECKED else if (own.isNotEmpty()) Lead.PICKED else Lead.WRITE
    ChoiceRow(own.ifEmpty { OWN_ANSWER }, if (own.isEmpty()) "" else "your own answer · tap to change it", lead, recommended = false) {
        said = TextFieldValue(own, TextRange(own.length))
        typing = true
    }
}

@Composable
fun QuestionCard(ask: QuestionAsk, onAnswer: (List<List<String>>) -> Unit, onReject: () -> Unit) {
    val scheme = MaterialTheme.colorScheme
    var picks by remember(ask.id) { mutableStateOf<Map<Int, List<String>>>(emptyMap()) }
    val single = ask.questions.size == 1 && !ask.questions[0].multiple
    val answers = ask.questions.indices.map { picks[it] ?: emptyList() }
    ChoiceCard {
        ask.questions.forEachIndexed { index, question ->
            Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                if (question.header.isNotBlank()) Label(question.header, color = scheme.tertiary)
                Text(question.question, style = MaterialTheme.typography.titleMedium, color = scheme.onSurface)
                val now = answers[index]
                val offered = question.options.map { it.label }
                question.options.forEach { option ->
                    val choice = choiceOf(option.label)
                    ChoiceRow(choice.label, option.description, leadOf(single, question.multiple, option.label in now), choice.recommended) {
                        if (single) onAnswer(listOf(listOf(option.label))) else picks = picks + (index to toggled(now, option.label, question.multiple))
                    }
                }
                if (question.custom) OwnRow(question, now.firstOrNull { it !in offered }.orEmpty()) { picks = picks + (index to withOwn(now, offered, it, question.multiple)) }
            }
        }
        Actions {
            Quiet("skip") { onReject() }
            if (!single || answers[0].isNotEmpty()) Forward("answer", enabled = complete(ask.questions.map { it.multiple }, answers)) { onAnswer(answers) }
        }
    }
}
