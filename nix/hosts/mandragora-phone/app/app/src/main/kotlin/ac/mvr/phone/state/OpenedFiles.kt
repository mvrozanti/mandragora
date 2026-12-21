package ac.mvr.phone.state

import ac.mvr.phone.logic.TEXT_VIEW_BYTES
import ac.mvr.phone.logic.fileName
import ac.mvr.phone.logic.textOf
import android.content.Context
import android.content.Intent
import android.webkit.MimeTypeMap
import androidx.core.content.FileProvider
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.IOException
import java.io.OutputStream

class Viewed(val name: String, val text: String, val cut: Boolean)

// Files a session sent, fetched into the cache and handed to the app that opens
// their type. Kept a day at most: they are fetched afresh on every tap anyway.
class OpenedFiles(private val context: Context) {
    private val root = File(context.cacheDir, "opened")

    fun slot(path: String): File {
        root.mkdirs()
        val stale = System.currentTimeMillis() - DAY_MS
        root.listFiles()?.filter { it.lastModified() < stale }?.forEach { it.deleteRecursively() }
        val dir = File(root, Integer.toHexString(path.hashCode())).apply { mkdirs() }
        return File(dir, fileName(path))
    }

    suspend fun fill(target: File, fetch: suspend (OutputStream) -> Unit) {
        val partial = File(target.path + ".part")
        try {
            partial.outputStream().use { fetch(it) }
            if (!partial.renameTo(target)) throw IOException("could not keep ${target.name}")
        } catch (err: IOException) {
            throw when (err.message.orEmpty().substringBefore(' ')) {
                "404" -> IOException("${target.name} is no longer on the desktop")
                "403" -> IOException("the desktop cannot read ${target.name}")
                else -> err
            }
        } finally {
            partial.delete()
        }
    }

    fun mimeOf(file: File): String? = MimeTypeMap.getSingleton().getMimeTypeFromExtension(file.extension.lowercase())

    fun text(file: File): Viewed? {
        val head = file.inputStream().use { input ->
            val out = ByteArrayOutputStream()
            val buffer = ByteArray(BUFFER)
            var n = 0
            while (out.size() <= TEXT_VIEW_BYTES && n >= 0) {
                n = input.read(buffer)
                if (n > 0) out.write(buffer, 0, n)
            }
            out.toByteArray()
        }
        return textOf(head)?.let { Viewed(file.name, it, head.size > TEXT_VIEW_BYTES) }
    }

    // The app for the file's type; with none, Android's "open with" for any type.
    fun view(file: File, mime: String?) {
        val uri = FileProvider.getUriForFile(context, context.packageName + ".opened", file)
        fun start(type: String) = runCatching {
            context.startActivity(
                Intent(Intent.ACTION_VIEW).setDataAndType(uri, type).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK),
            )
        }.isSuccess
        val opened = (mime != null && start(mime)) || start("*/*")
        if (!opened) throw IOException("no app on the phone opens ${file.name}")
    }

    private companion object {
        const val DAY_MS = 24 * 3600_000L
        const val BUFFER = 64 * 1024
    }
}
