package ac.mvr.phone.lockout

import ac.mvr.phone.net.BridgeConfig
import ac.mvr.phone.net.CodeAccess
import ac.mvr.phone.net.CodeBackends
import ac.mvr.phone.net.DesktopInfo
import ac.mvr.phone.net.Ports
import okhttp3.mockwebserver.Dispatcher
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import okhttp3.mockwebserver.RecordedRequest
import org.json.JSONObject
import java.util.concurrent.CopyOnWriteArrayList
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

// The desktop as the phone sees it, with real sockets: every path answers,
// takes the request and never answers ([silent]), or refuses it ([failing]).
class FakeDesk : AutoCloseable {
    data class Got(val session: String, val text: String)

    val silent = CopyOnWriteArrayList<String>()
    val failing = CopyOnWriteArrayList<String>()
    val got = CopyOnWriteArrayList<Got>()
    val asked = CopyOnWriteArrayList<String>()
    val answers = HashMap<String, String>()

    private val over = CountDownLatch(1)
    private val server = MockWebServer()

    init {
        server.dispatcher = object : Dispatcher() {
            override fun dispatch(request: RecordedRequest): MockResponse = answer(request)
        }
        server.start()
    }

    val config: BridgeConfig
        get() = BridgeConfig(
            desktop = DesktopInfo("127.0.0.1"),
            ports = server.port.let { Ports(it, it, it, it, it, it, it, it, it) },
            code = CodeBackends(listOf(CodeAccess("claude", port = server.port))),
        )

    private fun List<String>.match(path: String) = any { Regex(it).containsMatchIn(path) }

    private fun answer(request: RecordedRequest): MockResponse {
        val path = request.path.orEmpty().substringBefore('?')
        asked += path
        if (silent.match(path)) over.await(2, TimeUnit.MINUTES)
        return when {
            failing.match(path) -> json("""{"error": "not now"}""").setResponseCode(503)
            path.endsWith("/prompt_async") -> take(path, request)
            else -> (answers[request.path] ?: answers[path] ?: known("${request.method} $path"))?.let(::json) ?: MockResponse().setResponseCode(404)
        }
    }

    private fun take(path: String, request: RecordedRequest): MockResponse {
        val text = JSONObject(request.body.readUtf8()).getJSONArray("parts").getJSONObject(0).getString("text")
        got += Got(path.removePrefix("/session/").substringBefore('/'), text)
        return MockResponse().setResponseCode(204)
    }

    private fun known(call: String): String? = KNOWN.entries.firstOrNull { it.key.matches(call) }?.value

    private fun json(body: String) = MockResponse().setHeader("Content-Type", "application/json").setBody(body)

    override fun close() {
        over.countDown()
        server.shutdown()
    }

    private companion object {
        val KNOWN = mapOf(
            Regex("POST /session") to """{"id": "made", "title": "made", "directory": "/home/m"}""",
            Regex("POST /upload") to """{"path": "/tmp/notes.txt"}""",
            Regex("POST /api/transcribe") to """{"text": "said aloud", "language": "en"}""",
            Regex("GET /provider|GET /session/status|.* /session/[^/]+/(settings|abort)") to "{}",
            Regex("GET /(session.*|project|permission|question|screen|command)") to "[]",
        )
    }
}
