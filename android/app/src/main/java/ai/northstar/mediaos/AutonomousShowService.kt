package ai.northstar.mediaos

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.Service
import android.content.Intent
import android.media.MediaPlayer
import android.os.Build
import android.os.IBinder
import android.os.PowerManager
import android.content.pm.ServiceInfo
import java.io.File

/** Owns the local AI programme while the UI is backgrounded. No stream credentials are stored. */
class AutonomousShowService : Service() {
    companion object {
        const val START = "ai.northstar.show.START"
        const val STOP = "ai.northstar.show.STOP"
        const val EXTRA_MODEL_ID = "text_model_id"
        const val EXTRA_VOICE_ID = "voice_model_id"
        const val EXTRA_SPEAKER = "speaker"
        const val EXTRA_PERSONA = "persona"
        const val EXTRA_TOPIC = "topic"
        const val EXTRA_BROADCAST = "broadcast"
        private const val CHANNEL = "northstar_autonomous_show"
        private const val NOTIFICATION = 7103
        private const val PREFS = "northstar_autonomous_show"
    }

    private var textRuntime: LocalTextRuntime? = null
    private var voiceRuntime: KokoroTtsRuntime? = null
    private var director: AutonomousShowDirector? = null
    private var player: MediaPlayer? = null
    private var wakeLock: PowerManager.WakeLock? = null
    // A single in-flight load prevents duplicate runtimes when Start is tapped repeatedly.
    private var initializing = false
    private var programmeGeneration = 0L
    private val prefs by lazy { getSharedPreferences(PREFS, MODE_PRIVATE) }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        if (Build.VERSION.SDK_INT >= 26) {
            getSystemService(NotificationManager::class.java).createNotificationChannel(
                NotificationChannel(CHANNEL, "Northstar autonomous programme", NotificationManager.IMPORTANCE_LOW)
            )
        }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            STOP -> {
                prefs.edit().putBoolean("running", false).apply()
                stopProgramme()
                stopForeground(STOP_FOREGROUND_REMOVE)
                stopSelf()
                return START_NOT_STICKY
            }
            START -> {
                // Ignore duplicate start requests while this programme is loading or running.
                if (initializing || director?.isRunning() == true) return START_STICKY
                val modelId = intent.getStringExtra(EXTRA_MODEL_ID).orEmpty()
                val voiceId = intent.getStringExtra(EXTRA_VOICE_ID).orEmpty()
                val persona = intent.getStringExtra(EXTRA_PERSONA).orEmpty()
                val topic = intent.getStringExtra(EXTRA_TOPIC).orEmpty()
                if (modelId.isBlank() || voiceId.isBlank() || persona.isBlank() || topic.isBlank()) {
                    stopSelf()
                    return START_NOT_STICKY
                }
                prefs.edit().putBoolean("running", true)
                    .putString("model_id", modelId).putString("voice_id", voiceId)
                    .putString("persona", persona).putString("topic", topic)
                    .putInt("speaker", intent.getIntExtra(EXTRA_SPEAKER, 0))
                    .putBoolean("broadcast", intent.getBooleanExtra(EXTRA_BROADCAST, false)).apply()
                beginProgramme(modelId, voiceId, persona, topic,
                    intent.getIntExtra(EXTRA_SPEAKER, 0),
                    intent.getBooleanExtra(EXTRA_BROADCAST, false))
            }
            null -> {
                if (!prefs.getBoolean("running", false)) {
                    stopSelf()
                    return START_NOT_STICKY
                }
                beginProgramme(
                    prefs.getString("model_id", "").orEmpty(),
                    prefs.getString("voice_id", "").orEmpty(),
                    prefs.getString("persona", "").orEmpty(),
                    prefs.getString("topic", "").orEmpty(),
                    prefs.getInt("speaker", 0),
                    prefs.getBoolean("broadcast", false)
                )
            }
        }
        return START_STICKY
    }

    private fun beginProgramme(modelId: String, voiceId: String, persona: String, topic: String, speaker: Int, broadcast: Boolean) {
        if (initializing || director?.isRunning() == true) return
        initializing = true
        val generation = ++programmeGeneration
        startForegroundCompat("Loading on-device AI presenter")
        val power = getSystemService(PowerManager::class.java)
        if (wakeLock?.isHeld != true) {
            wakeLock = power.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "$packageName:NorthstarShow").apply {
                setReferenceCounted(false)
                acquire()
            }
        }
        val models = LocalModelStore(this).list()
        val textModel = models.firstOrNull { it.id == modelId && it.format == "litertlm" }
        val voiceModel = models.firstOrNull { it.id == voiceId && it.format == "tar.bz2" }
        if (textModel == null || voiceModel == null) {
            notifyStatus("Required local model package is missing")
            stopProgramme()
            prefs.edit().putBoolean("running", false).apply()
            stopSelf()
            return
        }
        val text = LocalTextRuntime(this)
        val voice = KokoroTtsRuntime(this)
        textRuntime = text
        voiceRuntime = voice
        text.loadBestAvailable(textModel.path).whenComplete { _, error ->
            // Stop/restart invalidates this callback; it must never resurrect an old programme.
            if (generation != programmeGeneration) return@whenComplete
            if (error != null) {
                notifyStatus("Text model failed to load")
                prefs.edit().putBoolean("running", false).apply()
                stopProgramme()
                stopSelf()
                return@whenComplete
            }
            if (textRuntime !== text) return@whenComplete
            initializing = false
            val show = AutonomousShowDirector(
                textRuntime = text,
                voiceRuntime = voice,
                voiceModel = voiceModel,
                speakerId = speaker,
                outputDirectory = File(filesDir, "streamer/programme"),
                onSegmentReady = { number, title, script, audio ->
                    val streamConnected = getSharedPreferences("northstar_streamer", MODE_PRIVATE)
                        .getBoolean("connected", false)
                    if (broadcast && streamConnected && prefs.getBoolean("running", false)) {
                        startService(Intent(this, StreamerBroadcastService::class.java).apply {
                            action = StreamerBroadcastService.ACTION_SPEECH
                            putExtra(StreamerBroadcastService.EXTRA_AUDIO_FILE, audio.absolutePath)
                        })
                        notifyStatus("LIVE • Segment " + number + ": " + title)
                    } else {
                        playLocal(audio)
                        notifyStatus(
                            if (broadcast) "RTMP is not connected; playing segment locally"
                            else "Local programme segment " + number + ": " + title
                        )
                    }
                },
                onError = { message ->
                    notifyStatus("Programme stopped: " + message)
                    prefs.edit().putBoolean("running", false).apply()
                    stopProgramme()
                    stopSelf()
                }
            )
            director = show
            runCatching { show.start(persona, topic) }
                .onSuccess { notifyStatus("Autonomous AI programme is running") }
                .onFailure {
                    notifyStatus("Programme could not start")
                    prefs.edit().putBoolean("running", false).apply()
                    stopProgramme()
                    stopSelf()
                }
        }
    }

    private fun playLocal(file: File) {
        if (!file.isFile) return
        runCatching {
            player?.release()
            player = MediaPlayer().apply {
                setDataSource(file.absolutePath)
                setOnCompletionListener { it.release(); if (player === it) player = null }
                setOnErrorListener { p, _, _ -> p.release(); if (player === p) player = null; true }
                prepare()
                start()
            }
        }.onFailure { notifyStatus("Local speech playback error") }
    }

    private fun startForegroundCompat(message: String) {
        val notification = Notification.Builder(this, CHANNEL)
            .setContentTitle("Northstar AI programme")
            .setContentText(message)
            .setSmallIcon(android.R.drawable.ic_media_play)
            .setOngoing(true).build()
        if (Build.VERSION.SDK_INT >= 29) {
            startForeground(NOTIFICATION, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PLAYBACK)
        } else startForeground(NOTIFICATION, notification)
    }

    private fun notifyStatus(message: String) {
        val notification = Notification.Builder(this, CHANNEL)
            .setContentTitle("Northstar AI programme")
            .setContentText(message)
            .setSmallIcon(android.R.drawable.ic_media_play)
            .setOngoing(true).build()
        getSystemService(NotificationManager::class.java).notify(NOTIFICATION, notification)
    }

    private fun stopProgramme() {
        // Invalidate any outstanding asynchronous model-load completion first.
        programmeGeneration += 1L
        initializing = false
        director?.close()
        director = null
        textRuntime?.close()
        textRuntime = null
        voiceRuntime?.close()
        voiceRuntime = null
        player?.release()
        player = null
        wakeLock?.let { if (it.isHeld) it.release() }
        wakeLock = null
    }

    override fun onDestroy() {
        stopProgramme()
        super.onDestroy()
    }
}
