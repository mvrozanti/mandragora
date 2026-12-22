package ac.mvr.phone.net

import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout
import okhttp3.RequestBody.Companion.toRequestBody
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.net.ServerSocket
import java.net.Socket
import kotlin.concurrent.thread

class HttpTest {

    // A desktop that takes the connection, and then only what [answer] says.
    private fun desktop(answer: (Socket) -> Unit = {}, test: suspend CoroutineScope.(String) -> Unit) {
        ServerSocket(0).use { server ->
            val held = mutableListOf<Socket>()
            thread(isDaemon = true) {
                runCatching {
                    while (true) server.accept().also { held += it }.let(answer)
                }
            }
            try {
                runBlocking { test("http://127.0.0.1:${server.localPort}") }
            } finally {
                held.forEach { it.close() }
            }
        }
    }

    private fun endsWhenCancelled(call: suspend (String) -> Unit) = desktop { url ->
        val outcome = CompletableDeferred<Throwable?>()
        val waiting = launch(Dispatchers.Default) {
            outcome.complete(runCatching { call(url) }.exceptionOrNull())
        }
        delay(300)
        assertTrue("the desktop never answers, so it is still waiting", waiting.isActive)
        waiting.cancel()
        withTimeout(2_000) { waiting.join() }
        assertTrue("cancelled, not reported as a failure: ${outcome.await()}", outcome.await() is CancellationException)
    }

    // 2026-12-22: ending voice mode while a transcription hung did nothing for minutes.
    @Test
    fun aTranscriptionThatHangsEndsWhenCancelled() = endsWhenCancelled { Http.upload("$it/api/transcribe", "clip".toRequestBody()) }

    @Test
    fun theDesktopVoiceThatHangsEndsWhenCancelled() = endsWhenCancelled { Http.bytes("$it/api/stt/speak", json.parseToJsonElement("{}")) }

    @Test
    fun aReadThatHangsEndsWhenCancelled() = endsWhenCancelled { Http.get("$it/api/lease", long = true) }

    @Test
    fun anEventStreamThatIsSilentEndsWhenCancelled() = endsWhenCancelled { url ->
        CodeClient("claude", { url }, { null }).events("/tmp").collect { }
    }

    @Test
    fun anAnswerStillArrives() = desktop({ socket ->
        socket.getInputStream().read(ByteArray(4_096))
        socket.getOutputStream().write("HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nhi".toByteArray())
        socket.close()
    }) { url ->
        assertEquals("hi", withTimeout(5_000) { async(Dispatchers.Default) { Http.get(url) }.await() })
    }
}
