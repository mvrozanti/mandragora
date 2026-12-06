package ac.mvr.phone.logic

const val KEY_MASK_LENGTH = 32

fun shownKey(value: String, hidden: Boolean): String = if (hidden) "•".repeat(KEY_MASK_LENGTH) else value

fun isAddress(kind: String): Boolean = kind.contains("address", ignoreCase = true)
