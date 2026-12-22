package ac.mvr.phone.net

import kotlinx.coroutines.CoroutineStart
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.ExperimentalCoroutinesApi
import kotlinx.coroutines.awaitCancellation
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.ensureActive
import kotlinx.coroutines.launch
import okhttp3.Call
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import java.io.IOException
import java.util.concurrent.atomic.AtomicBoolean

// A blocking read does not notice that nobody waits for it any more: on
// 2026-12-22 a transcription the desktop took minutes over held voice mode,
// and with it the message box of every session, until the read timed out, and
// no button could end it. Cancelling the coroutine closes the socket, so the
// read ends at once. Every call goes through here.
@OptIn(ExperimentalCoroutinesApi::class)
internal suspend fun <T> whileWanted(call: Call, block: suspend () -> T): T = coroutineScope {
    val over = AtomicBoolean()
    val guard = launch(Dispatchers.Default, CoroutineStart.UNDISPATCHED) {
        try {
            awaitCancellation()
        } finally {
            if (!over.get()) call.cancel()
        }
    }
    try {
        block()
    } catch (err: IOException) {
        ensureActive()
        throw err
    } finally {
        over.set(true)
        guard.cancel()
    }
}

internal suspend fun <T> OkHttpClient.answered(request: Request, read: (Response) -> T): T {
    val call = newCall(request)
    return whileWanted(call) { call.execute().use(read) }
}

// The desktop's own refusal as it is; anything else means it was not reached.
internal fun told(err: IOException, request: Request): IOException {
    val refused = err is Unreachable || err.message?.firstOrNull() in setOf('4', '5')
    return if (refused) err else Unreachable("${request.url.host} unreachable", err)
}
