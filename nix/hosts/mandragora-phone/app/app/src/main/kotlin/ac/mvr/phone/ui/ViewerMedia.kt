package ac.mvr.phone.ui

import android.net.Uri
import android.view.View
import androidx.annotation.OptIn
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.viewinterop.AndroidView
import androidx.compose.material3.MaterialTheme
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LifecycleEventEffect
import androidx.media3.common.AudioAttributes
import androidx.media3.common.C
import androidx.media3.common.MediaItem
import androidx.media3.common.PlaybackException
import androidx.media3.common.Player
import androidx.media3.common.util.UnstableApi
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.ui.PlayerView

// Taking audio focus pauses the phone's own music. A video stops when the app
// leaves the screen; sound goes on, as someone listening would expect.
@OptIn(UnstableApi::class)
@Composable
fun MediaBody(uri: Uri, video: Boolean, onFail: (String) -> Unit) {
    val context = LocalContext.current
    val backdrop = MaterialTheme.colorScheme.surface.toArgb()
    var position by rememberSaveable(uri.toString()) { mutableLongStateOf(0L) }
    val player = remember {
        val type = if (video) C.AUDIO_CONTENT_TYPE_MOVIE else C.AUDIO_CONTENT_TYPE_MUSIC
        ExoPlayer.Builder(context)
            .setAudioAttributes(AudioAttributes.Builder().setContentType(type).setUsage(C.USAGE_MEDIA).build(), true)
            .setHandleAudioBecomingNoisy(true)
            .setWakeMode(C.WAKE_MODE_LOCAL)
            .build()
            .apply {
                addListener(object : Player.Listener {
                    override fun onPlayerError(error: PlaybackException) {
                        val why = error.errorCodeName.removePrefix("ERROR_CODE_").lowercase().replace('_', ' ')
                        onFail("the phone cannot play this file ($why)")
                    }
                })
                setMediaItem(MediaItem.fromUri(uri), position)
                playWhenReady = true
                prepare()
            }
    }
    LifecycleEventEffect(Lifecycle.Event.ON_STOP) {
        position = player.currentPosition
        if (video) player.pause()
    }
    DisposableEffect(player) { onDispose { player.release() } }
    AndroidView(
        factory = {
            PlayerView(it).apply {
                this.player = player
                setShowNextButton(false)
                setShowPreviousButton(false)
                setShutterBackgroundColor(backdrop)
                setBackgroundColor(backdrop)
                keepScreenOn = video
                if (!video) {
                    controllerShowTimeoutMs = 0
                    controllerHideOnTouch = false
                    videoSurfaceView?.visibility = View.GONE
                    showController()
                }
            }
        },
        modifier = Modifier.fillMaxSize(),
    )
}
