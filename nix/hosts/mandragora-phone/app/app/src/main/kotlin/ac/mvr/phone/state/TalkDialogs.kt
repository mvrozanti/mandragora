package ac.mvr.phone.state

import ac.mvr.phone.logic.Phrases
import ac.mvr.phone.logic.Pick
import ac.mvr.phone.logic.submitKey
import ac.mvr.phone.net.PermissionAsk
import ac.mvr.phone.net.QuestionAsk
import ac.mvr.phone.net.ScreenAsk
import ac.mvr.phone.net.ScreenOption

private const val TYPED_MIN_WORDS = 3

// A dialog as voice mode sees it: what to say, the options to match an
// answer against, and what an answer does. `reply` says whether the answer
// settled the dialog; an answer it could not place leaves the dialog open.
class TalkDialog(val key: String, val question: String, val labels: List<String>, val voiced: Boolean, val reply: (Pick, String) -> Boolean)

private fun typedEnough(said: String): Boolean = said.split(' ').count { it.isNotBlank() } >= TYPED_MIN_WORDS

// The session's open dialog, from whichever of the three shapes it arrived
// in: a desktop terminal's dialog (the usual case, since phone sessions run in
// tmux), or a question or permission from a session the bridge runs itself.
// A key names the dialog by its question rather than by the bridge's id, which
// changes with every cursor move, so a dialog is read out once.
class TalkDialogs(private val code: CodeStore) {
    fun of(sid: String?, phrases: Phrases): TalkDialog? {
        val screen = code.screens.value.firstOrNull { it.sessionID == sid }
        val question = code.questions.value.firstOrNull { it.sessionID == sid }
        val ask = code.asks.value.firstOrNull { it.sessionID == sid }
        return screen?.let { screen(it, phrases) } ?: question?.let(::question) ?: ask?.let { permission(it, phrases) }
    }

    private fun screen(ask: ScreenAsk, phrases: Phrases): TalkDialog {
        val key = listOf(ask.sessionID, ask.title, ask.step, ask.review).joinToString("|")
        val listed = ask.options.filterNot { it.aside }
        return if (ask.review) review(ask, key, listed.map { it.key to it.label }, phrases) else choose(ask, key, listed)
    }

    private fun review(ask: ScreenAsk, key: String, listed: List<Pair<String, String>>, phrases: Phrases): TalkDialog {
        val submit = submitKey(listed)
        return TalkDialog(key, phrases.submit, listOf("Yes"), submit != null) { pick, _ ->
            when (pick) {
                is Pick.Option -> true.also { code.press(ask, submit ?: "escape") }
                Pick.Cancel -> true.also { code.press(ask, "escape") }
                Pick.Unknown -> false
            }
        }
    }

    private fun choose(ask: ScreenAsk, key: String, listed: List<ScreenOption>): TalkDialog {
        val choices = listed.filterNot { it.text }
        val own = listed.firstOrNull { it.text }
        return TalkDialog(key, ask.title.ifBlank { ask.waiting }, choices.map { it.label }, !ask.multiple && choices.isNotEmpty()) { pick, said ->
            when (pick) {
                is Pick.Option -> true.also { code.press(ask, choices[pick.index].key) }
                Pick.Cancel -> true.also { code.press(ask, "escape") }
                Pick.Unknown -> own != null && typedEnough(said) && true.also { code.press(ask, own.key, said) }
            }
        }
    }

    private fun question(ask: QuestionAsk): TalkDialog {
        val only = ask.questions.singleOrNull()
        val labels = only?.options?.map { it.label }.orEmpty()
        return TalkDialog("q" + ask.id, only?.question.orEmpty(), labels, only != null && !only.multiple && labels.isNotEmpty()) { pick, said ->
            when (pick) {
                is Pick.Option -> true.also { code.answer(ask, listOf(listOf(labels[pick.index]))) }
                Pick.Cancel -> true.also { code.rejectQuestion(ask) }
                Pick.Unknown -> only?.custom == true && typedEnough(said) && true.also { code.answer(ask, listOf(listOf(said))) }
            }
        }
    }

    private fun permission(ask: PermissionAsk, phrases: Phrases): TalkDialog =
        TalkDialog("p" + ask.id, "${phrases.permission} ${ask.permission}", listOf("Yes", "No"), true) { pick, _ ->
            when (pick) {
                is Pick.Option -> true.also { code.allow(ask, if (pick.index == 0) "once" else "reject") }
                Pick.Cancel -> true.also { code.allow(ask, "reject") }
                Pick.Unknown -> false
            }
        }
}
