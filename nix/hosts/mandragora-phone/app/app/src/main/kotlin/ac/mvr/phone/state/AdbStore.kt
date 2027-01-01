package ac.mvr.phone.state

import android.app.Application
import android.provider.Settings
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.withContext
import java.net.InetSocketAddress
import java.net.Socket

/**
 * Re-enables the phone's wireless-debug adb listener at boot and reports its
 * (random) port to the desktop over the bridge, so `scrcpy-phone` can connect
 * over the tailnet without a cable. The listener is reachable only on the
 * tailnet and only the desktop's already-authorized adb key may connect.
 *
 * Android switches wireless debugging off on every reboot; writing
 * `adb_wifi_enabled = 1` turns it back on. That needs `WRITE_SECURE_SETTINGS`,
 * granted once from the desktop (`adb shell pm grant ac.mvr.phone
 * android.permission.WRITE_SECURE_SETTINGS`); without it the write is a no-op.
 */
class AdbStore(private val store: Store, private val app: Application) {

    suspend fun ensure() {
        // Early and idempotent: flip the flag before anything else can race it.
        runCatching { Settings.Global.putInt(app.contentResolver, "adb_wifi_enabled", 1) }

        // adbd takes a moment to bind, and the tailnet may still be coming up;
        // discover + report, backing off until it lands or we give up.
        var attempt = 0
        while (attempt < RETRIES) {
            val port = discoverPort()
            if (port != null && runCatching { store.bridge.reportAdb(port) }.isSuccess) return
            attempt++
            delay(RETRY_MS)
        }
    }

    private suspend fun discoverPort(): Int? = withContext(Dispatchers.IO) {
        for (port in PORT_RANGE) if (isAdbListener(port)) return@withContext port
        null
    }

    /** True when 127.0.0.1:port answers a TLS ClientHello with a TLS record. */
    private fun isAdbListener(port: Int): Boolean = runCatching {
        Socket().use { socket ->
            socket.connect(InetSocketAddress("127.0.0.1", port), CONNECT_TIMEOUT_MS)
            socket.soTimeout = READ_TIMEOUT_MS
            socket.getOutputStream().write(TLS_CLIENT_HELLO)
            socket.getOutputStream().flush()
            val head = ByteArray(2)
            var got = 0
            while (got < 2) {
                val n = socket.getInputStream().read(head, got, 2 - got)
                if (n < 0) break
                got += n
            }
            got >= 2 && head[0].toInt() in TLS_RECORD_TYPES && head[1].toInt() == TLS_VERSION_MAJOR
        }
    }.getOrDefault(false)

    private companion object {
        const val RETRIES = 12
        const val RETRY_MS = 10_000L
        const val CONNECT_TIMEOUT_MS = 200
        const val READ_TIMEOUT_MS = 500
        // Android assigns wireless-debug its port in the 37000–44000 band; the
        // sweep stays cheap because closed loopback ports refuse instantly.
        val PORT_RANGE = 37000..44000
        val TLS_RECORD_TYPES = 0x14..0x17
        const val TLS_VERSION_MAJOR = 0x03

        // Minimal TLS 1.2 ClientHello (TLS_RSA_WITH_AES_128_CBC_SHA). Enough for
        // adbd's TLS listener to answer with a ServerHello or a fatal alert, both
        // of which begin with a TLS record header (type 0x14–0x17, version 0x03).
        val TLS_CLIENT_HELLO = byteArrayOf(
            0x16, 0x03, 0x01, 0x00, 0x2D,              // handshake record, length 45
            0x01, 0x00, 0x00, 0x29,                    // ClientHello, length 41
            0x03, 0x03,                                // TLS 1.2
            0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
            0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
            0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
            0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, // random (32)
            0x00,                                       // session id length 0
            0x00, 0x02, 0x00, 0x2F,                    // one cipher: TLS_RSA_WITH_AES_128_CBC_SHA
            0x01, 0x00,                                // one compression method: null
        )
    }
}
