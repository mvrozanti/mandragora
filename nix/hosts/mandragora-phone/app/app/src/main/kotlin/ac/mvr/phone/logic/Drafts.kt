package ac.mvr.phone.logic

const val NEW_DRAFT = "new"
const val SHARED_DRAFT = "shared"

data class Draft<F>(val text: String = "", val files: List<F> = emptyList()) {
    val empty: Boolean get() = text.isBlank() && files.isEmpty()
}

class Drafts<F> {
    var shown: String = NEW_DRAFT
        private set
    private val kept = HashMap<String, Draft<F>>()
    private val uploads = HashMap<String, Int>()
    private var sharing = false
    private var sharedInto: String? = null

    private fun keep(key: String, draft: Draft<F>) {
        if (draft.empty) kept.remove(key) else kept[key] = draft
    }

    private fun resolve(into: String): String = if (into == SHARED_DRAFT) sharedInto ?: SHARED_DRAFT else into

    fun show(key: String, box: Draft<F>): Draft<F> {
        var next = box
        if (key != shown) {
            keep(shown, box)
            shown = key
            next = kept.remove(key) ?: Draft()
        }
        if (!sharing) return next
        sharing = false
        sharedInto = key
        val shared = kept.remove(SHARED_DRAFT) ?: Draft()
        return Draft(withShared(next.text, shared.text), next.files + shared.files)
    }

    fun receive(text: String?) {
        if (!sharing) kept.remove(SHARED_DRAFT)
        sharing = true
        sharedInto = null
        val before = kept[SHARED_DRAFT] ?: Draft()
        keep(SHARED_DRAFT, before.copy(text = withShared(before.text, text)))
    }

    private fun merge(into: String, box: Draft<F>, change: (Draft<F>) -> Draft<F>): Draft<F>? {
        val key = resolve(into)
        if (key == shown) return change(box)
        keep(key, change(kept[key] ?: Draft()))
        return null
    }

    fun add(into: String, file: F, box: Draft<F>): Draft<F>? = merge(into, box) { it.copy(files = it.files + file) }

    fun putBack(into: String, words: String, files: List<F>, box: Draft<F>): Draft<F>? =
        merge(into, box) { now -> Draft(withRestored(now.text, words), files + now.files.filter { it !in files }) }

    fun rename(from: String, to: String) {
        if (shown == from) shown = to
        kept.remove(from)?.let { keep(to, it) }
        if (sharedInto == from) sharedInto = to
    }

    fun count(into: String, change: Int) {
        val now = (uploads[into] ?: 0) + change
        if (now <= 0) uploads.remove(into) else uploads[into] = now
    }

    // Whether what is put [into] a draft lands in the box on screen.
    fun shows(into: String): Boolean = resolve(into).let { it == shown || it == SHARED_DRAFT }

    val uploading: Boolean get() = uploads.keys.any(::shows)
}
