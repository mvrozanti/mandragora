package ac.mvr.phone

import ac.mvr.phone.net.SessionSettings
import org.junit.Assert.assertEquals
import org.junit.Test

class SessionSettingsTest {
    // The app sends this mode with every session it creates, so it overrides
    // the bridge's own default: "default" here made every new session ask.
    @Test
    fun aNewSessionStartsInAutoMode() {
        assertEquals("auto", SessionSettings().mode)
    }
}
