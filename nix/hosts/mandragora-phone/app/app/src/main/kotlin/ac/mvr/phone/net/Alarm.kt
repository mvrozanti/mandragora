package ac.mvr.phone.net

import ac.mvr.phone.BuildConfig
import kotlinx.serialization.Serializable
import okhttp3.Dns
import okhttp3.HttpUrl.Companion.toHttpUrl
import java.net.InetAddress
import java.util.concurrent.TimeUnit

@Serializable
data class Alarm(val event: Long, val title: String = "", val text: String = "", val link: String? = null, val test: Boolean = false)

@Serializable
data class AlarmState(val event: Long = 0, val alarm: Alarm? = null)

// Straight to the VPS over the tailnet, so an alarm still arrives with the desktop off.
class AlarmClient(private val base: String = BuildConfig.WATCH_URL) {
    private val host = base.toHttpUrl().host

    // The tailnet-only paths answer the VPS's tailnet address, not the public one the name resolves to.
    private val pinned = object : Dns {
        override fun lookup(hostname: String): List<InetAddress> =
            if (hostname == host) listOf(InetAddress.getByName(BuildConfig.WATCH_IP)) else Dns.SYSTEM.lookup(hostname)
    }

    private val client by lazy { Http.client.newBuilder().dns(pinned).connectTimeout(8, TimeUnit.SECONDS).readTimeout(70, TimeUnit.SECONDS).build() }

    suspend fun state(known: Long?, waitSeconds: Int): AlarmState {
        val seen = known?.let { "&known=$it" } ?: ""
        return json.decodeFromString(Http.get("$base/api/alarm?wait=$waitSeconds$seen", using = client))
    }

    suspend fun accept(event: Long): WatchAcked = json.decodeFromString(Http.post("$base/api/events/$event/ack", null, using = client))
}
