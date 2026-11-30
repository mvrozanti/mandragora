package ac.mvr.phone.state

import android.content.ClipData
import android.content.ClipboardManager
import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Environment
import android.provider.MediaStore
import android.provider.OpenableColumns
import android.webkit.MimeTypeMap
import java.io.File
import java.io.IOException
import java.io.InputStream
import java.io.OutputStream

class Picked(val name: String, val type: String, val length: Long, private val read: () -> InputStream?, private val spool: File?) {
    fun open(): InputStream? = read()

    fun release() {
        spool?.delete()
    }
}

class ShareFiles(private val context: Context) {
    fun pick(uri: Uri): Picked {
        val resolver = context.contentResolver
        val type = resolver.getType(uri) ?: "application/octet-stream"
        val (name, known) = describe(uri, type)
        if (known != null) return Picked(name, type, known, { resolver.openInputStream(uri) }, null)
        val spool = spool(uri, name)
        return Picked(name, type, spool.length(), { spool.inputStream() }, spool)
    }

    private fun describe(uri: Uri, type: String): Pair<String, Long?> {
        val columns = arrayOf(OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE)
        val row = runCatching {
            context.contentResolver.query(uri, columns, null, null, null)?.use { c ->
                if (!c.moveToFirst()) null
                else (if (c.isNull(0)) null else c.getString(0)) to (if (c.isNull(1)) null else c.getLong(1))
            }
        }.getOrNull()
        val shown = row?.first?.trim().orEmpty()
        val name = shown.ifEmpty {
            val ext = MimeTypeMap.getSingleton().getExtensionFromMimeType(type)
            if (ext != null) "file.$ext" else "file"
        }
        return name to row?.second?.takeIf { it > 0 }
    }

    private fun spool(uri: Uri, name: String): File {
        val target = File.createTempFile("share-", ".part", context.cacheDir)
        val input = context.contentResolver.openInputStream(uri)
        if (input == null) {
            target.delete()
            throw IOException("could not read $name")
        }
        input.use { stream -> target.outputStream().use { out -> stream.copyTo(out, 64 * 1024) } }
        return target
    }

    fun copy(text: String) {
        val clipboard = context.getSystemService(ClipboardManager::class.java) ?: return
        clipboard.setPrimaryClip(ClipData.newPlainText("share.mvr.ac", text))
    }

    fun shareText(text: String) {
        val send = Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, text)
        runCatching { context.startActivity(Intent.createChooser(send, null).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)) }
    }

    fun view(uri: Uri, mime: String): Boolean {
        val view = Intent(Intent.ACTION_VIEW).setDataAndType(uri, mime).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK)
        return runCatching { context.startActivity(view) }.isSuccess
    }

    suspend fun intoDownloads(name: String, mime: String, write: suspend (OutputStream) -> Unit): Uri {
        val resolver = context.contentResolver
        val values = ContentValues().apply {
            put(MediaStore.Downloads.DISPLAY_NAME, name)
            put(MediaStore.Downloads.MIME_TYPE, mime)
            put(MediaStore.Downloads.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS)
            put(MediaStore.Downloads.IS_PENDING, 1)
        }
        val uri = resolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values) ?: throw IOException("Android refused a new file in Download")
        runCatching {
            val out = resolver.openOutputStream(uri) ?: throw IOException("could not write $name")
            out.use { write(it) }
            resolver.update(uri, ContentValues().apply { put(MediaStore.Downloads.IS_PENDING, 0) }, null, null)
        }.onFailure { runCatching { resolver.delete(uri, null, null) } }.getOrThrow()
        return uri
    }
}
