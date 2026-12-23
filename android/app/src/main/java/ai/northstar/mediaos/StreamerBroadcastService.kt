package ai.northstar.mediaos

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Intent
import android.graphics.Canvas
import android.graphics.Color
import android.graphics.Paint
import android.graphics.RectF
import android.net.Uri
import android.os.Build
import android.os.IBinder
import android.os.Handler
import android.os.Looper
import android.os.PowerManager
import android.view.Surface
import android.content.pm.ServiceInfo
import com.pedro.common.ConnectChecker
import com.pedro.library.rtmp.RtmpStream
import com.pedro.library.util.sources.audio.AudioFileSource
import com.pedro.library.util.sources.video.NoVideoSource
import java.io.File
import java.io.FileOutputStream
import java.util.concurrent.Executors
import java.util.concurrent.ScheduledExecutorService
import java.util.concurrent.TimeUnit
import kotlin.math.sin

/**
 * Foreground RTMP broadcaster. The outgoing picture is rendered locally into
 * RootEncoder's SurfaceTexture; speech WAVs are encoded into the RTMP audio track.
 * Endpoint/stream key are memory-only and are never persisted or logged.
 */
class StreamerBroadcastService : Service(), ConnectChecker {
    companion object {
        const val ACTION_START = "ai.northstar.mediaos.stream.START"
        const val ACTION_STOP = "ai.northstar.mediaos.stream.STOP"
        const val ACTION_SPEECH = "ai.northstar.mediaos.stream.SPEECH"
        const val EXTRA_ENDPOINT = "endpoint"
        const val EXTRA_AUDIO_FILE = "audio_file"
        private const val CHANNEL_ID = "northstar_streamer"
        private const val NOTIFICATION_ID = 7102
        private const val WIDTH = 640
        private const val HEIGHT = 360
        private const val FPS = 15
        private const val SAMPLE_RATE = 24000
        private const val MAX_RECONNECT_ATTEMPTS = 5
    }

    private var stream: RtmpStream? = null
    private var renderSurface: Surface? = null
    private var renderer: ScheduledExecutorService? = null
    private val mainHandler = Handler(Looper.getMainLooper())
    private var silentAudioFile: File? = null
    private var speechToken = 0
    private var currentEndpoint: String? = null
    private var streamWakeLock: PowerManager.WakeLock? = null
    private var reconnectAttempts = 0
    private var reconnectRunnable: Runnable? = null
    private val streamPrefs by lazy { getSharedPreferences("northstar_streamer", MODE_PRIVATE) }

    private fun setConnected(connected: Boolean) {
        streamPrefs.edit().putBoolean("connected", connected).apply()
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        // A newly created service has no live encoder session. Clear any stale
        // connection marker left behind if Android killed the prior process.
        setConnected(false)
        createNotificationChannel()
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent == null) {
            stopSelf()
            return START_NOT_STICKY
        }
        when (intent.action) {
            ACTION_START -> {
                cancelReconnect()
                reconnectAttempts = 0
                val endpoint = intent.getStringExtra(EXTRA_ENDPOINT)?.trim().orEmpty()
                if (!StreamerProtocol.isValidEndpoint(endpoint)) {
                    stopSelf()
                    return START_NOT_STICKY
                }
                startForegroundCompat("Preparing local presenter stream")
                startBroadcast(endpoint)
            }
            ACTION_STOP -> {
                cancelReconnect()
                stopBroadcast()
                stopForeground(STOP_FOREGROUND_REMOVE)
                stopSelf()
            }
            ACTION_SPEECH -> {
                val path = intent.getStringExtra(EXTRA_AUDIO_FILE)
                if (!path.isNullOrBlank()) playSpeech(File(path))
            }
        }
        return START_NOT_STICKY
    }

    private fun startForegroundCompat(message: String) {
        val notification = buildNotification(message)
        if (Build.VERSION.SDK_INT >= 29) {
            startForeground(NOTIFICATION_ID, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PLAYBACK)
        } else {
            startForeground(NOTIFICATION_ID, notification)
        }
    }

    private fun createNotificationChannel() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val manager = getSystemService(NotificationManager::class.java)
            manager.createNotificationChannel(
                NotificationChannel(CHANNEL_ID, "Northstar live broadcast", NotificationManager.IMPORTANCE_LOW)
            )
        }
    }

    private fun buildNotification(message: String): Notification {
        val builder = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            Notification.Builder(this, CHANNEL_ID)
        } else {
            @Suppress("DEPRECATION")
            Notification.Builder(this)
        }
        return builder
            .setContentTitle("Northstar AI Streamer")
            .setContentText(message)
            .setSmallIcon(android.R.drawable.ic_media_play)
            .setOngoing(true)
            .build()
    }

    private fun updateNotification(message: String) {
        getSystemService(NotificationManager::class.java).notify(NOTIFICATION_ID, buildNotification(message))
    }

    private fun startBroadcast(endpoint: String) {
        if (stream?.isStreaming == true) return
        currentEndpoint = endpoint
        setConnected(false)
        try {
            val silence = ensureSilentWav()
            silentAudioFile = silence
            val audio = AudioFileSource(this, Uri.fromFile(silence), true)
            val rtmp = RtmpStream(this, this, NoVideoSource(), audio)
            stream = rtmp
            check(rtmp.prepareVideo(WIDTH, HEIGHT, 850_000, FPS)) { "This phone cannot prepare an H.264 video encoder at 640×360." }
            check(rtmp.prepareAudio(SAMPLE_RATE, false, 64_000)) { "This phone cannot prepare a 24 kHz mono AAC audio encoder." }
            acquireStreamWakeLock()
            rtmp.startStream(endpoint)
            renderSurface = Surface(rtmp.getSurfaceTexture())
            startAvatarRenderer()
            updateNotification("Connecting to RTMP server")
        } catch (failure: Throwable) {
            updateNotification("Stream setup failed: ${failure.message ?: "unknown error"}")
            stopBroadcast()
            stopSelf()
        }
    }

    private fun startAvatarRenderer() {
        val surface = renderSurface ?: return
        renderer?.shutdownNow()
        val startedAt = System.nanoTime()
        renderer = Executors.newSingleThreadScheduledExecutor()
        renderer?.scheduleAtFixedRate({
            var canvas: Canvas? = null
            try {
                canvas = surface.lockCanvas(null)
                drawAvatar(canvas, (System.nanoTime() - startedAt) / 1_000_000_000f)
            } catch (_: Throwable) {
                // A transient surface teardown is handled by stopBroadcast().
            } finally {
                if (canvas != null) {
                    try { surface.unlockCanvasAndPost(canvas) } catch (_: Throwable) { }
                }
            }
        }, 0, 1000L / FPS, TimeUnit.MILLISECONDS)
    }

    private fun drawAvatar(canvas: Canvas, seconds: Float) {
        canvas.drawColor(Color.rgb(13, 24, 42))
        val paint = Paint(Paint.ANTI_ALIAS_FLAG)
        paint.color = Color.rgb(27, 45, 68)
        canvas.drawRoundRect(RectF(18f, 18f, WIDTH - 18f, HEIGHT - 18f), 24f, 24f, paint)
        paint.color = Color.rgb(24, 139, 112)
        canvas.drawCircle(WIDTH / 2f, 154f, 104f, paint)
        paint.color = Color.rgb(231, 185, 149)
        canvas.drawCircle(WIDTH / 2f, 154f, 94f, paint)
        paint.color = Color.rgb(32, 41, 56)
        canvas.drawCircle(WIDTH / 2f - 31f, 137f, 7f, paint)
        canvas.drawCircle(WIDTH / 2f + 31f, 137f, 7f, paint)
        paint.color = Color.rgb(116, 62, 67)
        val mouth = 5f + (sin(seconds * 8f) + 1f) * 8f
        canvas.drawOval(RectF(WIDTH / 2f - 18f, 187f - mouth / 2f, WIDTH / 2f + 18f, 187f + mouth / 2f), paint)
        paint.color = Color.WHITE
        paint.textSize = 22f
        paint.textAlign = Paint.Align.CENTER
        canvas.drawText("NORTHSTAR • AI HOST", WIDTH / 2f, 316f, paint)
        paint.textSize = 14f
        paint.color = Color.rgb(160, 190, 205)
        canvas.drawText("LIVE PRESENTER", WIDTH / 2f, 338f, paint)
    }

    private fun ensureSilentWav(): File {
        val file = File(filesDir, "streamer/silence-24k-mono.wav")
        if (file.isFile && file.length() >= 44L + SAMPLE_RATE) return file
        file.parentFile?.mkdirs()
        val sampleCount = SAMPLE_RATE
        val dataBytes = sampleCount * 2
        FileOutputStream(file).use { output ->
            output.write(StreamerProtocol.silentWavHeader(SAMPLE_RATE, sampleCount))
            output.write(ByteArray(dataBytes))
        }
        return file
    }

    private fun playSpeech(file: File) {
        if (!file.isFile || file.length() <= 44L) return
        val activeStream = stream ?: return
        if (!activeStream.isStreaming) return
        val token = ++speechToken
        try {
            val speechSource = AudioFileSource(this, Uri.fromFile(file), false) { isLoop ->
                if (!isLoop && token == speechToken) {
                    mainHandler.post {
                        if (token == speechToken && stream?.isStreaming == true) {
                            runCatching {
                                val silence = AudioFileSource(this, Uri.fromFile(ensureSilentWav()), true)
                                activeStream.changeAudioSource(silence)
                            }.onFailure {
                                updateNotification("Speech ended; silent audio reset failed")
                            }
                        }
                    }
                }
            }
            activeStream.changeAudioSource(speechSource)
            updateNotification("Streaming AI host speech")
        } catch (failure: Throwable) {
            updateNotification("Could not queue host speech: ${failure.message ?: "audio error"}")
        }
    }

    private fun acquireStreamWakeLock() {
        val powerManager = getSystemService(PowerManager::class.java)
        if (streamWakeLock?.isHeld != true) {
            streamWakeLock = powerManager.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "$packageName:NorthstarStreamer").apply {
                setReferenceCounted(false)
                acquire()
            }
        }
    }

    private fun cancelReconnect() {
        reconnectRunnable?.let { mainHandler.removeCallbacks(it) }
        reconnectRunnable = null
    }

    private fun scheduleReconnect() {
        mainHandler.post {
            val endpoint = currentEndpoint ?: return@post
            // A failed/disconnected RTMP stream is commonly no longer marked streaming.
            // Keep retrying while the session endpoint is active, not while encoder reports streaming.
            if (!StreamerProtocol.shouldScheduleReconnect(
                    sessionActive = currentEndpoint != null,
                    retryPending = reconnectRunnable != null,
                    attempts = reconnectAttempts,
                    maxAttempts = MAX_RECONNECT_ATTEMPTS
                )
            ) {
                if (reconnectAttempts >= MAX_RECONNECT_ATTEMPTS) {
                    updateNotification("Reconnect limit reached; start a new broadcast session")
                    stopBroadcast()
                    stopForeground(STOP_FOREGROUND_REMOVE)
                    stopSelf()
                }
                return@post
            }
            val delayMs = StreamerProtocol.reconnectDelayMs(reconnectAttempts)
            reconnectAttempts++
            val task = Runnable {
                reconnectRunnable = null
                if (currentEndpoint != endpoint) return@Runnable
                stopBroadcast()
                startBroadcast(endpoint)
            }
            reconnectRunnable = task
            updateNotification("Connection lost; retry $reconnectAttempts/$MAX_RECONNECT_ATTEMPTS in ${delayMs / 1000}s")
            mainHandler.postDelayed(task, delayMs)
        }
    }

    private fun stopBroadcast() {
        setConnected(false)
        currentEndpoint = null
        speechToken++
        renderer?.shutdownNow()
        renderer = null
        renderSurface?.release()
        renderSurface = null
        runCatching { stream?.release() }
        streamWakeLock?.let { lock -> if (lock.isHeld) lock.release() }
        streamWakeLock = null
        stream = null
        currentEndpoint = null
    }

    override fun onDestroy() {
        cancelReconnect()
        stopBroadcast()
        super.onDestroy()
    }

    override fun onConnectionStarted(url: String) {
        updateNotification("Connecting to broadcast destination")
    }

    override fun onConnectionSuccess() {
        setConnected(true)
        mainHandler.post {
            reconnectAttempts = 0
            cancelReconnect()
            updateNotification("LIVE • RTMP connection established")
        }
    }

    override fun onConnectionFailed(reason: String) {
        setConnected(false)
        // Do not expose endpoint or stream key in notifications/logs.
        updateNotification("Connection failed: ${reason.take(120)}")
        scheduleReconnect()
    }

    override fun onDisconnect() {
        setConnected(false)
        updateNotification("Broadcast disconnected")
        scheduleReconnect()
    }

    override fun onAuthError() {
        setConnected(false)
        updateNotification("Broadcast authentication failed; check the stream key")
    }

    override fun onAuthSuccess() {
        updateNotification("Broadcast authentication accepted")
    }

    override fun onNewBitrate(bitrate: Long) {
        updateNotification("LIVE • Upload bitrate ${bitrate / 1000} kbps")
    }
}
