package ac.mvr.phone.state

import ac.mvr.phone.logic.TEXT_VIEW_BYTES
import ac.mvr.phone.logic.fileEnding
import ac.mvr.phone.logic.safeName
import ac.mvr.phone.logic.textOf
import android.content.ClipData
import android.content.ClipboardManager
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.webkit.MimeTypeMap
import androidx.core.content.FileProvider
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import java.io.ByteArrayOutputStream
import java.io.File
import java.io.IOException
import java.io.OutputStream

// The manifest name under which other apps hand files over.
const val OPEN_HERE = "ac.mvr.phone.OpenHere"

class Viewed(val name: String, val text: String, val cut: Boolean)

// Files on their way to the viewer, kept in the cache a day at most.
class OpenedFiles(private val context: Context) {
    private val root = File(context.cacheDir, "opened")

    fun slot(key: String, name: String): File {
        root.mkdirs()
        val stale = System.currentTimeMillis() - DAY_MS
        root.listFiles()?.filter { it.lastModified() < stale }?.forEach { it.deleteRecursively() }
        val dir = File(root, Integer.toHexString(key.hashCode())).apply { mkdirs() }
        return File(dir, safeName(name))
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

    suspend fun copy(uri: Uri, name: String, out: OutputStream) = withContext(Dispatchers.IO) {
        val input = context.contentResolver.openInputStream(uri) ?: throw IOException("could not read $name")
        input.use { it.copyTo(out) }
    }

    fun mimeOf(name: String): String? = MimeTypeMap.getSingleton().getMimeTypeFromExtension(fileEnding(name))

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

    // The phone's app for the type or, when `choose` or none is set, Android's list without this app in it.
    fun view(at: Uri, name: String, mime: String?, choose: Boolean = false) {
        val uri = if (at.scheme == "file") lent(File(at.path.orEmpty())) else at
        val view = Intent(Intent.ACTION_VIEW).setDataAndType(uri, mime ?: "*/*").addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK)
        val list = Intent.createChooser(view, null)
            .putExtra(Intent.EXTRA_EXCLUDE_COMPONENTS, arrayOf(ComponentName(context, OPEN_HERE)))
            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK)
        fun start(intent: Intent) = runCatching { context.startActivity(intent) }.isSuccess
        val opened = (!choose && mime != null && start(view)) || start(list)
        if (!opened) throw IOException("no app on the phone opens $name")
    }

    fun share(file: File, mime: String?) {
        val uri = lent(file)
        val send = Intent(Intent.ACTION_SEND).setType(mime ?: "*/*").putExtra(Intent.EXTRA_STREAM, uri).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        // Without the clip Android's list has no preview and may not be allowed to read the file.
        send.clipData = ClipData.newRawUri(file.name, uri)
        context.startActivity(Intent.createChooser(send, null).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK))
    }

    fun copy(file: File, mime: String?) {
        val clipboard = context.getSystemService(ClipboardManager::class.java) ?: throw IOException("the phone has no clipboard")
        clipboard.setPrimaryClip(ClipData(file.name, arrayOf(mime ?: "application/octet-stream"), ClipData.Item(lent(file))))
    }

    // The address under which other apps may read a file of this one's.
    private fun lent(file: File): Uri = FileProvider.getUriForFile(context, context.packageName + ".opened", file)

    private companion object {
        const val DAY_MS = 24 * 3600_000L
        const val BUFFER = 64 * 1024
    }
}
