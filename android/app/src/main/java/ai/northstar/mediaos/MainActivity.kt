package ai.northstar.mediaos

import android.net.Uri
import android.media.MediaPlayer
import android.app.DownloadManager
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.Checkbox
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Tab
import androidx.compose.material3.TabRow
import androidx.compose.material3.TextButton
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.runtime.DisposableEffect
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.compose.ui.text.input.PasswordVisualTransformation
import java.security.MessageDigest
import java.util.Locale
import java.util.concurrent.CompletableFuture

private data class StoryboardShot(
    val id: String,
    val title: String,
    val prompt: String,
)

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent { MaterialTheme { NorthstarApp() } }
    }
}

@Composable
private fun NorthstarApp() {
    val context = LocalContext.current
    val modelStore = remember { LocalModelStore(context) }
    val modelDownloader = remember { ModelDownloadManager(context, modelStore) }
    val trendRepository = remember { TrendRepository(context) }
    val learningStore = remember { LocalLearningStore(context) }
    val projectStore = remember { ProjectStore(context) }
    val textRuntime = remember { LocalTextRuntime(context) }
    val whisperRuntime = remember { WhisperRuntime(context) }
    val kokoroRuntime = remember { KokoroTtsRuntime(context) }
    val textRanker = remember { LocalTextPreferenceRanker(context) }
    val datasetStore = remember { LocalDatasetStore(context) }
    val videoComposer = remember { LocalVideoComposer(context) }
    // WAN generation is isolated in a local Vulkan process; prompts and outputs stay on-device.
    val wanModelManager = remember { WanVideoModelManager(context) }
    val wanVideoRuntime = remember { WanVideoRuntime(context) }
    val mainHandler = remember { Handler(Looper.getMainLooper()) }
    val device = remember { DeviceProfile.detect(context) }
    val nativeCoreVersion = remember { NativeBridge.coreVersion() }
    val nativeRouting = remember { NativeBridge.mobileRoutingAvailable() }

    var models by remember { mutableStateOf(modelStore.list()) }
    var trackedDownloads by remember { mutableStateOf<Map<Long, String>>(emptyMap()) }
    var downloadRefresh by remember { mutableIntStateOf(0) }
    LaunchedEffect(trackedDownloads) {
        while (trackedDownloads.isNotEmpty()) {
            kotlinx.coroutines.delay(1000)
            downloadRefresh++
        }
    }
    var catalogueModels by remember { mutableStateOf(modelDownloader.catalogue()) }
    var trendRegion by remember { mutableStateOf("US") }
    var trendSnapshot by remember { mutableStateOf(trendRepository.cached()) }
    var showStarterPrompt by remember { mutableStateOf(!context.getSharedPreferences("northstar-first-run", Context.MODE_PRIVATE).getBoolean("starter_prompt_seen", false)) }
    var projects by remember { mutableStateOf(projectStore.list()) }
    var projectAssets by remember { mutableStateOf(emptyList<LocalMediaAsset>()) }
    var projectDeliverables by remember { mutableStateOf(emptyList<LocalTextDeliverable>()) }
    var learningResults by remember { mutableStateOf(learningStore.recent()) }
    var datasets by remember { mutableStateOf(datasetStore.list()) }
    var selectedTab by remember { mutableIntStateOf(0) }
    var selectedProjectId by remember { mutableStateOf<String?>(null) }
    var projectPendingDelete by remember { mutableStateOf<MediaProject?>(null) }
    var projectTitle by remember { mutableStateOf("") }
    var projectBrand by remember { mutableStateOf("") }
    var projectBrief by remember { mutableStateOf("") }
    var projectAspect by remember { mutableStateOf("16:9") }
    var aiPrompt by remember { mutableStateOf("") }
    var aiOutput by remember { mutableStateOf("") }
    var status by remember { mutableStateOf("Offline workspace ready") }
    var runtimeStatus by remember { mutableStateOf("No local language model loaded") }
    var rankerStatus by remember { mutableStateOf("No Northstar text preference model trained yet") }
    var datasetModality by remember { mutableStateOf("text") }
    var datasetSourceName by remember { mutableStateOf("") }
    var datasetLicenseId by remember { mutableStateOf("") }
    var activeTextModel by remember { mutableStateOf<LocalModel?>(null) }
    var pendingWhisperModel by remember { mutableStateOf<LocalModel?>(null) }
    var whisperBusy by remember { mutableStateOf(false) }
    var whisperOutput by remember { mutableStateOf("") }
    var voiceText by remember { mutableStateOf("") }
    var voiceSpeakerId by remember { mutableIntStateOf(0) }
    var voiceBusy by remember { mutableStateOf(false) }
    var voiceStatus by remember { mutableStateOf("Install the Kokoro voice package from Models to enable offline voiceovers.") }
    var voiceOutputFile by remember { mutableStateOf<java.io.File?>(null) }
    val whisperAudioPicker = rememberLauncherForActivityResult(ActivityResultContracts.GetContent()) { uri ->
        val selectedModel = pendingWhisperModel
        if (uri != null && selectedModel != null) {
            whisperBusy = true
            whisperOutput = "Running Whisper locally on this phone…"
            whisperRuntime.transcribe(selectedModel.path, uri).whenComplete { result, error ->
                mainHandler.post {
                    whisperBusy = false
                    whisperOutput = if (error == null) result else "Transcription failed: ${error.cause?.message ?: error.message}"
                }
            }
        }
    }
    var pendingExport by remember { mutableStateOf<LocalTextDeliverable?>(null) }
    var pendingTrainingArchive by remember { mutableStateOf<java.io.File?>(null) }
    var pendingVideoExport by remember { mutableStateOf<java.io.File?>(null) }
    var pendingWanVideoExport by remember { mutableStateOf<java.io.File?>(null) }
    var wanPackReady by remember { mutableStateOf(wanModelManager.installed()) }
    val wanEngineAvailable = remember { java.io.File(context.applicationInfo.nativeLibraryDir, "libquartz-wan.so").isFile }
    var wanDownloading by remember { mutableStateOf(false) }
    var wanGenerating by remember { mutableStateOf(false) }
    var wanDownloadLabel by remember { mutableStateOf("Not downloaded") }
    var wanDownloadProgress by remember { mutableFloatStateOf(0f) }
    var wanPrompt by remember { mutableStateOf("") }
    var storyboardShots by remember {
        mutableStateOf(
            listOf(
                StoryboardShot("shot-1", "Shot 1 · Opening", ""),
                StoryboardShot("shot-2", "Shot 2 · Main action", ""),
                StoryboardShot("shot-3", "Shot 3 · Closing", "")
            )
        )
    }
    var wanStatus by remember { mutableStateOf("Wan2.1 text-to-video is ready to set up") }
    var streamerSession by remember { mutableStateOf(false) }
    var streamerRtmpUrl by remember { mutableStateOf("") }
    var streamerBroadcastRequested by remember { mutableStateOf(false) }
    var streamerPersona by remember { mutableStateOf("A friendly, curious virtual host who explains topics clearly, asks viewers questions and avoids making up facts.") }
    var streamerTopic by remember { mutableStateOf("Welcome viewers and introduce today's show.") }
    var streamerChatInput by remember { mutableStateOf("") }
    var streamerReply by remember { mutableStateOf("") }
    var streamerBusy by remember { mutableStateOf(false) }
    var streamerVoiceFile by remember { mutableStateOf<java.io.File?>(null) }
    var streamerStatus by remember { mutableStateOf("Local presenter preview is ready. Load a text model and install Kokoro voice to enable AI speech.") }
    val streamerHistory = remember { mutableStateListOf<String>() }
    val streamerPrefs = remember { context.getSharedPreferences("northstar-streamer", Context.MODE_PRIVATE) }
    var streamerSpeaking by remember { mutableStateOf(false) }
    var streamerPlayer by remember { mutableStateOf<MediaPlayer?>(null) }
    var autonomousShowDirector by remember { mutableStateOf<AutonomousShowDirector?>(null) }
    var autonomousShowRunning by remember { mutableStateOf(false) }
    DisposableEffect(Unit) {
        onDispose {
            autonomousShowDirector?.close()
            autonomousShowDirector = null
            streamerPlayer?.release()
            streamerPlayer = null
            streamerSpeaking = false
        }
    }
    fun playStreamerAudio(file: java.io.File) {
        if (streamerBroadcastRequested) {
            runCatching {
                val intent = Intent(context, StreamerBroadcastService::class.java).apply {
                    action = StreamerBroadcastService.ACTION_SPEECH
                    putExtra(StreamerBroadcastService.EXTRA_AUDIO_FILE, file.absolutePath)
                }
                context.startService(intent)
            }.onFailure { streamerStatus = "Could not send speech to RTMP service: ${it.message}" }
        }
        runCatching {
            streamerPlayer?.release()
            val player = MediaPlayer()
            streamerPlayer = player
            player.setDataSource(file.absolutePath)
            player.setOnCompletionListener {
                streamerSpeaking = false
                streamerPlayer = null
                it.release()
            }
            player.setOnErrorListener { failed, _, _ ->
                streamerSpeaking = false
                streamerPlayer = null
                failed.release()
                true
            }
            player.prepare()
            player.start()
            streamerSpeaking = true
        }.onFailure {
            streamerSpeaking = false
            streamerStatus = "Speech playback failed: ${it.message}"
        }
    }
    if (streamerHistory.isEmpty()) streamerHistory.addAll(streamerPrefs.getStringSet("history", emptySet()).orEmpty().sorted())

    // Every reviewed result triggers a bounded local learning attempt.
    // The ranker only promotes a candidate after source-disjoint validation beats baseline.
    val attemptTextLearning = {
        rankerStatus = "Building a local snapshot and checking for a trainable batch…"
        CompletableFuture.supplyAsync {
            val snapshot = learningStore.exportTrainingSnapshot(java.io.File(context.filesDir, "training/snapshot"))
            val report = textRanker.train(learningStore.trainingExamples())
            snapshot to report
        }.whenComplete { result, error ->
            mainHandler.post {
                rankerStatus = if (error != null) {
                    "Learning attempt failed: ${error.cause?.message ?: error.message}"
                } else {
                    val (snapshot, report) = result
                    "Auto snapshot: ${snapshot.train}/${snapshot.validation}/${snapshot.test} train/validation/test. " +
                        "${report.message} Samples ${report.samples}; validation ${(report.validationAccuracy * 100).toInt()}%; " +
                        "baseline ${(report.majorityBaseline * 100).toInt()}%."
                }
            }
        }
    }

    DisposableEffect(textRuntime) {
        onDispose { textRuntime.close() }
    }

    DisposableEffect(whisperRuntime) {
        onDispose { whisperRuntime.close() }
    }

    DisposableEffect(kokoroRuntime) {
        onDispose { kokoroRuntime.close() }
    }

    DisposableEffect(wanVideoRuntime) {
        onDispose { wanVideoRuntime.close(); wanModelManager.cancelDownload() }
    }

    DisposableEffect(modelDownloader) {
        val receiver = object : BroadcastReceiver() {
            override fun onReceive(receiverContext: Context?, intent: Intent?) {
                if (intent?.action != DownloadManager.ACTION_DOWNLOAD_COMPLETE) return
                val downloadId = intent.getLongExtra(DownloadManager.EXTRA_DOWNLOAD_ID, -1L)
                if (downloadId < 0L) return
                trackedDownloads = trackedDownloads - downloadId
                status = "Download complete; verifying model size and SHA-256…"
                CompletableFuture.supplyAsync { modelDownloader.finishDownload(downloadId) }
                    .whenComplete { model, error ->
                        mainHandler.post {
                            if (error != null) {
                                status = "Model download rejected or failed: " + (error.cause?.message ?: error.message)
                            } else {
                                models = modelStore.list()
                                status = "Installed and verified " + model.fileName + ". AI inference stays on this phone."
                            }
                        }
                    }
            }
        }
        val filter = IntentFilter(DownloadManager.ACTION_DOWNLOAD_COMPLETE)
        if (Build.VERSION.SDK_INT >= 33) {
            context.registerReceiver(receiver, filter, Context.RECEIVER_NOT_EXPORTED)
        } else {
            @Suppress("DEPRECATION")
            context.registerReceiver(receiver, filter)
        }
        onDispose { runCatching { context.unregisterReceiver(receiver) } }
    }

    val datasetPicker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri: Uri? ->
        if (uri != null) {
            if (datasetSourceName.isBlank() || datasetLicenseId.isBlank()) {
                status = "Enter the dataset source name and license identifier before importing"
            } else {
                status = "Importing licensed dataset locally…"
                CompletableFuture.supplyAsync {
                    val source = datasetStore.importSource(uri, datasetModality.trim().lowercase(), datasetSourceName, datasetLicenseId)
                    val manifest = java.io.File(context.filesDir, "datasets/dataset-manifest.json")
                    manifest.parentFile?.mkdirs()
                    manifest.writeText(datasetStore.exportManifest())
                    source
                }.whenComplete { source, error ->
                    mainHandler.post {
                        if (error != null) status = "Dataset import failed: ${error.cause?.message ?: error.message}"
                        else {
                            datasets = datasetStore.list()
                            status = "Imported ${source.modality} dataset ${source.fileName}; training remains disabled until rights review"
                        }
                    }
                }
            }
        }
    }

    val exportPicker = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("text/plain")) { uri: Uri? ->
        val item = pendingExport
        if (uri != null && item != null) {
            runCatching {
                val bytes = java.io.File(item.path).readBytes()
                context.contentResolver.openOutputStream(uri).use { stream ->
                    requireNotNull(stream) { "Cannot open export destination" }.write(bytes)
                }
            }.onSuccess { status = "Exported ${item.title}" }
                .onFailure { status = "Export failed: ${it.message}" }
        }
        pendingExport = null
    }

    val archiveExportPicker = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("application/zip")) { uri: Uri? ->
        val archive = pendingTrainingArchive
        if (uri != null && archive != null) {
            runCatching {
                context.contentResolver.openOutputStream(uri).use { stream ->
                    requireNotNull(stream) { "Cannot open training export destination" }
                    archive.inputStream().buffered().use { it.copyTo(stream) }
                }
            }.onSuccess { status = "Exported local training snapshot archive" }
                .onFailure { status = "Training archive export failed: ${it.message}" }
        }
        pendingTrainingArchive = null
    }

    val videoExportPicker = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("video/mp4")) { uri: Uri? ->
        val video = pendingVideoExport
        if (uri != null && video != null) {
            runCatching {
                context.contentResolver.openOutputStream(uri).use { stream ->
                    requireNotNull(stream) { "Cannot open video export destination" }
                    video.inputStream().buffered().use { it.copyTo(stream) }
                }
            }.onSuccess { status = "Exported MP4 to selected destination" }
                .onFailure { status = "Video export failed: ${it.message}" }
        }
        pendingVideoExport = null
    }

    val wanVideoExportPicker = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("video/webm")) { uri: Uri? ->
        val video = pendingWanVideoExport
        if (uri != null && video != null) {
            runCatching {
                context.contentResolver.openOutputStream(uri).use { stream ->
                    requireNotNull(stream) { "Cannot open Wan video export destination" }
                    video.inputStream().buffered().use { it.copyTo(stream) }
                }
            }.onSuccess { status = "Exported locally generated Wan2.1 WebM video" }
                .onFailure { status = "Wan video export failed: ${it.message}" }
        }
        pendingWanVideoExport = null
    }

    val assetPicker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri: Uri? ->
        val projectId = selectedProjectId
        if (uri != null && projectId != null) {
            status = "Importing media asset locally…"
            CompletableFuture.supplyAsync { projectStore.importAsset(projectId, uri) }
                .whenComplete { asset, error ->
                    mainHandler.post {
                        if (error != null) {
                            status = "Asset import failed: ${error.cause?.message ?: error.message}"
                        } else {
                            projectAssets = projectStore.listAssets(projectId)
                            status = "Imported local ${asset.mediaType}: ${asset.fileName}"
                        }
                    }
                }
        }
    }

    val picker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri: Uri? ->
        if (uri != null) {
            status = "Importing model locally and calculating SHA-256…"
            CompletableFuture.supplyAsync { modelStore.importModel(uri) }
                .whenComplete { model, error ->
                    mainHandler.post {
                        if (error != null) {
                            status = "Model import failed: ${error.cause?.message ?: error.message}"
                        } else {
                            status = "Imported ${model.fileName} · SHA-256 verified"
                            models = modelStore.list()
                        }
                    }
                }
        }
    }

    fun loadLocalModel(model: LocalModel, accelerator: LocalAccelerator) {
        runtimeStatus = "Loading ${model.fileName} on $accelerator…"
        textRuntime.load(model.path, accelerator).whenComplete { result, error ->
            mainHandler.post {
                if (error == null) activeTextModel = model
                runtimeStatus = error?.cause?.message ?: result ?: "Model load failed"
            }
        }
    }

    fun loadBestLocalModel(model: LocalModel) {
        runtimeStatus = "Selecting the fastest safe on-device accelerator…"
        textRuntime.loadBestAvailable(model.path).whenComplete { result, error ->
            mainHandler.post {
                if (error == null) activeTextModel = model
                runtimeStatus = error?.cause?.message ?: result ?: "Model load failed"
            }
        }
    }

    if (showStarterPrompt && models.isEmpty()) {
        AlertDialog(
            onDismissRequest = {
                showStarterPrompt = false
                context.getSharedPreferences("northstar-first-run", Context.MODE_PRIVATE).edit().putBoolean("starter_prompt_seen", true).apply()
            },
            title = { Text("Set up Northstar AI") },
            text = { Text("Download the recommended 614 MB Qwen3 starter model over Wi-Fi. It will be stored on this phone and used for local inference. This is optional and can be removed later.") },
            confirmButton = {
                TextButton(onClick = {
                    val item = catalogueModels.firstOrNull { it.recommended }
                    if (item == null) {
                        status = "No starter model is available in the catalogue"
                    } else {
                        runCatching {
                            val id = modelDownloader.startDownload(item, device)
                            trackedDownloads = trackedDownloads + (id to item.name)
                            status = "Starter model queued. Open Models to monitor live progress."
                        }.onFailure { status = "Starter model not available on this device: " + it.message }
                    }
                    context.getSharedPreferences("northstar-first-run", Context.MODE_PRIVATE).edit().putBoolean("starter_prompt_seen", true).apply()
                    showStarterPrompt = false
                }) { Text("Download on Wi-Fi") }
            },
            dismissButton = {
                TextButton(onClick = {
                    showStarterPrompt = false
                    context.getSharedPreferences("northstar-first-run", Context.MODE_PRIVATE).edit().putBoolean("starter_prompt_seen", true).apply()
                }) { Text("Later") }
            }
        )
    }
    projectPendingDelete?.let { target ->
        AlertDialog(
            onDismissRequest = { projectPendingDelete = null },
            title = { Text("Delete ${target.title}?") },
            text = { Text("This removes the project, its imported media and its saved drafts from this device. Captured learning records are retained.") },
            confirmButton = {
                TextButton(onClick = {
                    runCatching { projectStore.deleteProject(target.id) }
                        .onSuccess {
                            if (selectedProjectId == target.id) {
                                selectedProjectId = null
                                projectAssets = emptyList()
                                projectDeliverables = emptyList()
                            }
                            projects = projectStore.list()
                            status = "Project and its local files deleted"
                        }
                        .onFailure { status = "Project deletion failed: ${it.message}" }
                    projectPendingDelete = null
                }) { Text("Delete") }
            },
            dismissButton = {
                TextButton(onClick = { projectPendingDelete = null }) { Text("Cancel") }
            }
        )
    }

    Scaffold { padding ->
        Column(
            Modifier.fillMaxSize().padding(padding).padding(18.dp).verticalScroll(rememberScrollState())
        ) {
            Text("NORTHSTAR", style = MaterialTheme.typography.headlineMedium)
            Text("MEDIAOS · MOBILE AI STUDIO", style = MaterialTheme.typography.labelMedium)
            Spacer(Modifier.height(8.dp))
            Text(status, style = MaterialTheme.typography.bodySmall)
            Spacer(Modifier.height(14.dp))
            TabRow(selectedTabIndex = selectedTab) {
                listOf("Studio", "Models", "Learning", "Trends", "Voice", "Streamer").forEachIndexed { index, title ->
                    Tab(selected = selectedTab == index, onClick = { selectedTab = index }, text = { Text(title) })
                }
            }
            Spacer(Modifier.height(12.dp))

            when (selectedTab) {
                0 -> {
                    Text("Production workspace", style = MaterialTheme.typography.titleLarge)
                    Text("Projects, assets and model execution stay on this device.")
                    Spacer(Modifier.height(8.dp))
                    OutlinedTextField(projectTitle, { projectTitle = it }, label = { Text("Project title") }, modifier = Modifier.fillMaxWidth())
                    OutlinedTextField(projectBrand, { projectBrand = it }, label = { Text("Brand / product") }, modifier = Modifier.fillMaxWidth())
                    OutlinedTextField(projectBrief, { projectBrief = it }, label = { Text("Creative brief") }, modifier = Modifier.fillMaxWidth(), minLines = 2)
                    Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                        listOf("16:9", "9:16", "1:1", "4:3", "3:4").forEach { ratio ->
                            OutlinedButton(onClick = { projectAspect = ratio }) {
                                Text(if (projectAspect == ratio) "✓ $ratio" else ratio)
                            }
                        }
                    }
                    Button(
                        onClick = {
                            val id = selectedProjectId
                            if (id != null) {
                                runCatching { projectStore.updateProject(id, projectTitle, projectBrand, projectBrief, projectAspect) }
                                    .onSuccess {
                                        projects = projectStore.list()
                                        status = "Project details updated locally"
                                    }
                                    .onFailure { status = "Project update failed: ${it.message}" }
                            }
                        },
                        enabled = selectedProjectId != null && projectTitle.isNotBlank()
                    ) { Text("Save changes to selected project") }

                    Button(onClick = {
                        runCatching { projectStore.create(projectTitle, projectBrand, projectBrief, projectAspect) }
                            .onSuccess {
                                selectedProjectId = it.id
                                projectAssets = emptyList()
                                projectDeliverables = emptyList()
                                projectTitle = ""; projectBrand = ""; projectBrief = ""
                                projects = projectStore.list()
                                status = "Project created locally"
                            }
                            .onFailure { status = "Project not created: ${it.message}" }
                    }, enabled = projectTitle.isNotBlank()) { Text("Create production project") }

                    Text("Projects", style = MaterialTheme.typography.titleMedium)
                    if (projects.isEmpty()) Text("No projects yet. Create the first media project above.")
                    projects.forEach { project ->
                        MetricCard(project.title, "${project.brand} · ${project.aspectRatio}\n${project.brief}")
                        OutlinedButton(onClick = {
                            selectedProjectId = project.id
                            projectAssets = projectStore.listAssets(project.id)
                            projectDeliverables = projectStore.listDeliverables(project.id)
                            projectTitle = project.title
                            projectBrand = project.brand
                            projectBrief = project.brief
                            projectAspect = project.aspectRatio
                            status = "Loaded project details for editing"
                        }) {
                            Text(if (selectedProjectId == project.id) "Selected / editing" else "Select to edit")
                        }
                        OutlinedButton(onClick = { projectPendingDelete = project }) {
                            Text("Delete project")
                        }
                    }

                    if (selectedProjectId != null) {
                        Text("Project media assets", style = MaterialTheme.typography.titleMedium)
                        OutlinedButton(onClick = { assetPicker.launch(arrayOf("image/*", "video/*", "audio/*")) }) {
                            Text("Import image / video / audio")
                        }
                        if (projectAssets.isEmpty()) Text("No reference or source media imported for this project.")
                        projectAssets.forEach { asset ->
                            MetricCard(asset.fileName, "${asset.mediaType.uppercase()} · ${asset.bytes / (1024 * 1024)} MB · ${asset.sha256.take(12)}…")
                        }
                        if (projectAssets.any { it.mediaType == "image" || it.mediaType == "video" }) {
                            Button(onClick = {
                                val stamp = System.currentTimeMillis()
                                val output = java.io.File(context.filesDir, "exports/northstar-$stamp.mp4")
                                status = "Assembling local video with Android hardware codecs…"
                                videoComposer.exportProject(projectAssets, output).whenComplete { file, error ->
                                    mainHandler.post {
                                        if (error != null) {
                                            status = "Video assembly failed: ${error.cause?.message ?: error.message}"
                                        } else {
                                            pendingVideoExport = file
                                            status = "Local MP4 assembled · ${file.length() / (1024 * 1024)} MB"
                                            videoExportPicker.launch("northstar-$stamp.mp4")
                                        }
                                    }
                                }
                            }) { Text("Assemble and export MP4") }
                        }
                    }

                    Text("WAN 2.1 · Multi-shot storyboard", style = MaterialTheme.typography.titleMedium)
                    Text("Create a sequence of separately generated neural video shots. Northstar generates them in storyboard order, saves each shot to the selected project, then joins them into one MP4. Keep the shared description consistent to help preserve the subject and visual style.")
                    OutlinedTextField(
                        value = wanPrompt,
                        onValueChange = { wanPrompt = it },
                        label = { Text("Shared subject, setting and visual style") },
                        modifier = Modifier.fillMaxWidth(),
                        minLines = 2
                    )
                    storyboardShots.forEachIndexed { index, shot ->
                        Card(modifier = Modifier.fillMaxWidth()) {
                            Column(
                                modifier = Modifier.fillMaxWidth().padding(12.dp),
                                verticalArrangement = Arrangement.spacedBy(8.dp)
                            ) {
                                Row(verticalAlignment = Alignment.CenterVertically) {
                                    Text(shot.title, style = MaterialTheme.typography.titleSmall)
                                    Spacer(Modifier.weight(1f))
                                    if (storyboardShots.size > 1) {
                                        TextButton(onClick = {
                                            storyboardShots = storyboardShots.filterNot { it.id == shot.id }
                                        }) { Text("Remove") }
                                    }
                                }
                                OutlinedTextField(
                                    value = shot.title,
                                    onValueChange = { value ->
                                        storyboardShots = storyboardShots.map {
                                            if (it.id == shot.id) it.copy(title = value) else it
                                        }
                                    },
                                    label = { Text("Shot title") },
                                    modifier = Modifier.fillMaxWidth(),
                                    singleLine = true
                                )
                                OutlinedTextField(
                                    value = shot.prompt,
                                    onValueChange = { value ->
                                        storyboardShots = storyboardShots.map {
                                            if (it.id == shot.id) it.copy(prompt = value) else it
                                        }
                                    },
                                    label = { Text("What happens in this shot?") },
                                    modifier = Modifier.fillMaxWidth(),
                                    minLines = 2
                                )
                                Text("Shot ${index + 1} · 17 frames · 8 fps · generated independently", style = MaterialTheme.typography.bodySmall)
                            }
                        }
                    }
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        OutlinedButton(
                            onClick = {
                                if (storyboardShots.size < 8) {
                                    val number = storyboardShots.size + 1
                                    storyboardShots = storyboardShots + StoryboardShot(
                                        "shot-${System.currentTimeMillis()}",
                                        "Shot $number",
                                        ""
                                    )
                                }
                            },
                            enabled = storyboardShots.size < 8 && !wanGenerating
                        ) { Text("Add shot") }
                        Text("${storyboardShots.size} / 8 shots", style = MaterialTheme.typography.bodySmall)
                    }
                    MetricCard("Wan engine", wanStatus)
                    Button(
                        onClick = {
                            val pack = runCatching { wanModelManager.installedDirectory() }
                                .getOrElse {
                                    wanStatus = "Wan model pack is not installed. Open Models to download it."
                                    return@Button
                                }
                            val projectId = selectedProjectId
                            if (projectId == null) {
                                wanStatus = "Create or select a project before generating a storyboard."
                                return@Button
                            }
                            val shots = storyboardShots.toList()
                            if (wanPrompt.isBlank() || shots.any { it.prompt.isBlank() || it.title.isBlank() }) {
                                wanStatus = "Enter the shared visual description and a title and prompt for every shot."
                                return@Button
                            }
                            wanGenerating = true
                            wanStatus = "Preparing ${shots.size} storyboard shots…"
                            CompletableFuture.supplyAsync {
                                val generatedAssets = mutableListOf<LocalMediaAsset>()
                                shots.forEachIndexed { index, shot ->
                                    val fullPrompt = "${wanPrompt.trim()}. Shot: ${shot.prompt.trim()}"
                                    mainHandler.post {
                                        wanStatus = "Generating shot ${index + 1}/${shots.size}: ${shot.title}"
                                    }
                                    val clip = wanVideoRuntime.generate(pack, fullPrompt) { line ->
                                        mainHandler.post { wanStatus = "Shot ${index + 1}/${shots.size}: $line" }
                                    }.get()
                                    val asset = projectStore.importGeneratedAsset(
                                        projectId, clip, "video", "video/webm"
                                    )
                                    generatedAssets += asset
                                    mainHandler.post {
                                        projectAssets = projectStore.listAssets(projectId)
                                        wanStatus = "Shot ${index + 1}/${shots.size} generated and saved"
                                    }
                                }
                                val stamp = System.currentTimeMillis()
                                val output = java.io.File(context.filesDir, "exports/northstar-storyboard-$stamp.mp4")
                                mainHandler.post { wanStatus = "Joining ${generatedAssets.size} shots into the final MP4…" }
                                videoComposer.exportProject(generatedAssets, output).get()
                            }.whenComplete { file, error ->
                                mainHandler.post {
                                    wanGenerating = false
                                    if (error != null) {
                                        wanStatus = "Storyboard stopped: ${error.cause?.message ?: error.message}. Completed shots remain saved in the project."
                                    } else {
                                        pendingVideoExport = file
                                        wanStatus = "Storyboard complete · ${shots.size} generated shots · ${file.length() / (1024 * 1024)} MB MP4"
                                        videoExportPicker.launch(file.name)
                                    }
                                }
                            }
                        },
                        enabled = wanPackReady && !wanGenerating && !wanDownloading &&
                            wanPrompt.isNotBlank() && storyboardShots.isNotEmpty() &&
                            storyboardShots.all { it.title.isNotBlank() && it.prompt.isNotBlank() } &&
                            selectedProjectId != null && wanEngineAvailable && Build.VERSION.SDK_INT >= 29 &&
                            device.totalRamMb >= 12_288L &&
                            device.supportedAbis.any { it == "arm64-v8a" }
                    ) { Text(if (wanGenerating) "Generating storyboard…" else "Generate all shots and export MP4") }
                    if (wanGenerating) {
                        OutlinedButton(onClick = {
                            wanVideoRuntime.cancel()
                            wanGenerating = false
                            wanStatus = "Wan generation cancellation requested. Already completed shots remain saved."
                        }) { Text("Cancel storyboard") }
                    }
                    Text("Mobile profile: each shot is 416×240, 17 frames at 8 fps. This produces a short sequence; longer projects can use more shots. WAN requires ARM64, Vulkan and at least 12 GB RAM. Visual identity between independently generated shots is prompt-guided, not guaranteed frame-locked continuity.")
                    Spacer(Modifier.height(12.dp))

                    MetricCard("Native Rust engine", nativeCoreVersion)
                    MetricCard("Rust mobile routing module", nativeRouting)
                    if (selectedProjectId != null) {
                        Text("Project scripts and drafts", style = MaterialTheme.typography.titleMedium)
                        if (projectDeliverables.isEmpty()) Text("No generated scripts or drafts saved yet.")
                        projectDeliverables.forEach { item ->
                            MetricCard(item.title, "TEXT · ${item.bytes} bytes · SHA-256 ${item.sha256.take(12)}…")
                            OutlinedButton(onClick = {
                                pendingExport = item
                                exportPicker.launch("${item.title}.txt")
                            }) { Text("Export draft") }
                        }
                    }

                    MetricCard("Device", device.device)
                    MetricCard("Compute", "${device.cpuCores} CPU cores · ${device.totalRamMb} MB RAM")
                    MetricCard("Available storage", String.format(Locale.US, "%.1f GB", device.availableStorageGb))
                    MetricCard("Model packages", models.size.toString())
                    MetricCard("Training-eligible positive examples", learningStore.eligibleCount().toString())

                    Spacer(Modifier.height(10.dp))
                    Text("Local AI assistant", style = MaterialTheme.typography.titleMedium)
                    Text(runtimeStatus, style = MaterialTheme.typography.bodySmall)
                    OutlinedTextField(
                        value = aiPrompt, onValueChange = { aiPrompt = it },
                        label = { Text("Ask the local model to plan or write") },
                        modifier = Modifier.fillMaxWidth(), minLines = 2
                    )
                    Button(onClick = {
                        val model = activeTextModel
                        if (model == null) {
                            runtimeStatus = "Load a local .litertlm model first"
                        } else {
                            val project = projects.firstOrNull { it.id == selectedProjectId }
                            val effectivePrompt = buildString {
                                if (project != null) {
                                    append("PROJECT TITLE: ${project.title}\nBRAND/PRODUCT: ${project.brand}\n")
                                    append("CREATIVE BRIEF: ${project.brief}\nASPECT RATIO: ${project.aspectRatio}\n")
                                    append("LOCAL REFERENCE ASSETS: ")
                                    append(projectAssets.joinToString { "${it.mediaType}:${it.fileName}" })
                                    append("\n\n")
                                }
                                append("USER REQUEST:\n")
                                append(aiPrompt)
                            }
                            runtimeStatus = "Generating locally…"
                            textRuntime.generate(effectivePrompt).whenComplete { result, error ->
                                mainHandler.post {
                                    if (error != null) {
                                        runtimeStatus = "Generation failed: ${error.cause?.message ?: error.message}"
                                    } else {
                                        aiOutput = result ?: ""
                                        val stamp = System.currentTimeMillis()
                                        val output = java.io.File(context.filesDir, "outputs/text-$stamp.txt")
                                        output.parentFile?.mkdirs()
                                        output.writeText(aiOutput)
                                        selectedProjectId?.let { projectId ->
                                            runCatching {
                                                projectStore.saveTextDeliverable(projectId, "Draft $stamp", aiOutput)
                                                projectDeliverables = projectStore.listDeliverables(projectId)
                                            }.onFailure { status = "Draft saved to outputs but project save failed: ${it.message}" }
                                        }
                                        runCatching {
                                            learningStore.captureGeneratedResult(
                                                task = "text_generation",
                                                modelId = model.id,
                                                modelRevision = model.sha256,
                                                prompt = effectivePrompt,
                                                inputSha256 = sha256Hex(effectivePrompt.toByteArray()),
                                                outputPath = output.absolutePath,
                                                sourceGroupId = selectedProjectId ?: "standalone-$stamp",
                                                licenseId = "pending-license-review:${model.id}",
                                            )
                                        }.onSuccess {
                                            learningResults = learningStore.recent()
                                            val predicted = textRanker.score(effectivePrompt, aiOutput)
                                            runtimeStatus = if (predicted == null) {
                                                "Completed locally · result captured for review"
                                            } else {
                                                "Completed locally · captured · learned preference score ${(predicted * 100).toInt()}%"
                                            }
                                        }.onFailure {
                                            runtimeStatus = "Generated, but learning receipt failed: ${it.message}"
                                        }
                                    }
                                }
                            }
                        }
                    }, enabled = aiPrompt.isNotBlank()) { Text("Generate offline") }
                    if (aiOutput.isNotBlank()) MetricCard("Local model output", aiOutput)
                }

                1 -> {
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                        Text("Local model library", style = MaterialTheme.typography.titleLarge)
                        Button(onClick = { picker.launch(arrayOf("*/*")) }) { Text("Import") }
                    }
                    Text("Models download over HTTPS and run locally. Live progress, downloaded size, verification and cancellation are shown below.")
                    val currentDownloadRefresh = downloadRefresh
                    if (trackedDownloads.isNotEmpty()) {
                        Text("Active downloads", style = MaterialTheme.typography.titleMedium)
                        trackedDownloads.forEach { (downloadId, modelName) ->
                            val manager = context.getSystemService(Context.DOWNLOAD_SERVICE) as DownloadManager
                            val cursor = manager.query(DownloadManager.Query().setFilterById(downloadId))
                            var progressText = "Checking download status…"
                            var progressValue = 0f
                            var canCancel = true
                            cursor?.use { row ->
                                if (row.moveToFirst()) {
                                    val downloaded = row.getLong(row.getColumnIndexOrThrow(DownloadManager.COLUMN_BYTES_DOWNLOADED_SO_FAR))
                                    val total = row.getLong(row.getColumnIndexOrThrow(DownloadManager.COLUMN_TOTAL_SIZE_BYTES))
                                    val downloadStatus = row.getInt(row.getColumnIndexOrThrow(DownloadManager.COLUMN_STATUS))
                                    val reason = row.getInt(row.getColumnIndexOrThrow(DownloadManager.COLUMN_REASON))
                                    progressValue = if (total > 0L) (downloaded.toFloat() / total.toFloat()).coerceIn(0f, 1f) else 0f
                                    progressText = when (downloadStatus) {
                                        DownloadManager.STATUS_PENDING -> "Queued · waiting for Wi-Fi"
                                        DownloadManager.STATUS_RUNNING -> "Downloading · ${(progressValue * 100).toInt()}% · ${downloaded / (1024 * 1024)} / ${if (total > 0) total / (1024 * 1024) else "—"} MB"
                                        DownloadManager.STATUS_PAUSED -> "Paused · ${downloaded / (1024 * 1024)} MB downloaded · reason $reason"
                                        DownloadManager.STATUS_SUCCESSFUL -> "Downloaded · verifying SHA-256…"
                                        DownloadManager.STATUS_FAILED -> "Download failed · Android error $reason"
                                        else -> "Download status unavailable"
                                    }
                                    canCancel = downloadStatus != DownloadManager.STATUS_SUCCESSFUL
                                } else {
                                    progressText = "Download record no longer available"
                                }
                            }
                            MetricCard(modelName, progressText)
                            androidx.compose.material3.LinearProgressIndicator(progress = { progressValue }, modifier = Modifier.fillMaxWidth())
                            OutlinedButton(onClick = {
                                manager.remove(downloadId)
                                trackedDownloads = trackedDownloads - downloadId
                                status = "Cancelled $modelName download"
                            }, enabled = canCancel) { Text("Cancel download") }
                        }
                    } else {
                        Text("No downloads currently tracked. Tap Download on a compatible model to begin.")
                    }
                    Spacer(Modifier.height(8.dp))
                    Text("Northstar model catalogue", style = MaterialTheme.typography.titleMedium)
                    OutlinedButton(onClick = {
                        status = "Refreshing model catalogue..."
                        CompletableFuture.supplyAsync { modelDownloader.refreshCatalogue() }
                            .whenComplete { refreshed, error ->
                                mainHandler.post {
                                    if (error != null) {
                                        status = "Catalogue refresh failed; using cached catalogue: " + (error.cause?.message ?: error.message)
                                    } else {
                                        catalogueModels = refreshed
                                        status = "Model catalogue updated: " + refreshed.size + " packages"
                                    }
                                }
                            }
                    }) { Text("Refresh online catalogue") }
                    catalogueModels.forEach { item ->
                        val installed = models.any { it.sha256.equals(item.sha256, ignoreCase = true) }
                        val incompatibility = modelDownloader.compatibility(item, device)
                        MetricCard(item.name, item.description + "\n" + (item.sizeBytes / (1024 * 1024)) + " MB · " + item.license + " · " + item.runtime)
                        if (installed) {
                            Text("Installed and checksum verified", color = MaterialTheme.colorScheme.primary)
                        } else {
                            if (incompatibility != null) Text(incompatibility, color = MaterialTheme.colorScheme.error)
                            Button(onClick = {
                                runCatching {
                                    val id = modelDownloader.startDownload(item, device)
                                    trackedDownloads = trackedDownloads + (id to item.name)
                                    status = "Queued " + item.name + ". Live progress is shown above."
                                }.onFailure { status = "Cannot download model: " + it.message }
                            }, enabled = incompatibility == null) {
                                Text("Download · Wi-Fi only")
                            }
                        }
                        OutlinedButton(onClick = {
                            runCatching { context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(item.licenseUrl))) }
                                .onFailure { status = "Cannot open model licence: " + it.message }
                        }) { Text("Review model licence") }
                    }
                    Spacer(Modifier.height(14.dp))
                    Text("Lightweight AI model families", style = MaterialTheme.typography.titleMedium)
                    Text("Northstar selects models by RAM, storage and supported runtime. A model is only downloadable and runnable when its package and Android adapter are verified.")
                    LightweightModelRegistry.families.forEach { family ->
                        val deviceCompatible = device.totalRamMb >= family.minimumRamMb
                        MetricCard(
                            family.name,
                            "${family.modality} · ${family.approximatePackage}\nRuntime: ${family.runtime}\nStatus: ${family.status}\n${family.deviceNote}"
                        )
                        if (!deviceCompatible) {
                            Text(
                                "This phone has ${device.totalRamMb} MB RAM; this family recommends at least ${family.minimumRamMb} MB.",
                                color = MaterialTheme.colorScheme.error
                            )
                        }
                    }
                    Spacer(Modifier.height(14.dp))
                    Text("WAN 2.1 · Local neural video generation", style = MaterialTheme.typography.titleMedium)
                    MetricCard(
                        "Wan2.1 T2V 1.3B · Q4",
                        "Text-to-video diffusion model · 4.73 GB download · Apache-2.0 model weights · stable-diffusion.cpp Vulkan runtime"
                    )
                    Text("Requires ARM64, Android 9+, Vulkan GPU, at least 12 GB RAM and about 6 GB free storage. The model is downloaded separately and never bundled into the APK.")
                    if (!wanEngineAvailable) MetricCard("Wan engine not packaged in this APK", "The base APK build is decoupled from this optional 12 GB+ Vulkan engine. Do not download the 4.73 GB model pack until the engine is installed.")
                    if (device.totalRamMb < 12_288L) {
                        Text("This device reports ${device.totalRamMb} MB RAM. It is below the 12 GB minimum for this Wan mobile profile; generation is disabled on this device.", color = MaterialTheme.colorScheme.error)
                    }
                    if (wanPackReady) {
                        Text("Wan model pack installed · all three model files passed SHA-256 verification", color = MaterialTheme.colorScheme.primary)
                    } else {
                        Text(wanDownloadLabel)
                        androidx.compose.material3.LinearProgressIndicator(
                            progress = { wanDownloadProgress },
                            modifier = Modifier.fillMaxWidth()
                        )
                        Button(onClick = {
                            wanDownloading = true
                            wanDownloadProgress = 0f
                            wanDownloadLabel = "Preparing Wan2.1 model files…"
                            CompletableFuture.supplyAsync {
                                wanModelManager.download { fileName, downloaded, total ->
                                    mainHandler.post {
                                        wanDownloadLabel = "$fileName · ${downloaded / (1024 * 1024)} / ${total / (1024 * 1024)} MB"
                                        wanDownloadProgress = if (total > 0L) (downloaded.toFloat() / total.toFloat()).coerceIn(0f, 1f) else 0f
                                    }
                                }
                            }.whenComplete { _, error ->
                                mainHandler.post {
                                    wanDownloading = false
                                    if (error != null) {
                                        wanDownloadLabel = "Wan download failed: ${error.cause?.message ?: error.message}"
                                    } else {
                                        wanPackReady = wanModelManager.installed()
                                        wanDownloadProgress = 1f
                                        wanDownloadLabel = "Wan2.1 model pack downloaded and verified"
                                        wanStatus = "Wan2.1 is installed and ready for local generation"
                                    }
                                }
                            }
                        }, enabled = wanEngineAvailable && !wanDownloading && !wanPackReady && Build.VERSION.SDK_INT >= 29 && device.totalRamMb >= 12_288L &&
                            device.availableStorageGb >= 6.0 && device.supportedAbis.any { it == "arm64-v8a" }) {
                            Text(if (wanDownloading) "Downloading Wan2.1…" else "Download Wan2.1 · 4.73 GB")
                        }
                        if (wanDownloading) {
                            OutlinedButton(onClick = {
                                wanModelManager.cancelDownload()
                                wanDownloadLabel = "Cancellation requested; verified partial files are kept for resume"
                            }) { Text("Cancel Wan download") }
                        }
                    }
                    OutlinedButton(onClick = {
                        runCatching { context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse("https://huggingface.co/off-grid-ai/Wan2.1-T2V-1.3B-GGUF"))) }
                            .onFailure { status = "Cannot open Wan model card: ${it.message}" }
                    }) { Text("Open Wan model card and license") }
                    Text("Optional manual import", style = MaterialTheme.typography.titleMedium)
                    if (models.isEmpty()) Text("No models installed yet. Download a compatible starter pack or import one from storage.")
                    models.forEach { model ->
                        MetricCard(model.fileName, "${model.format.uppercase()} · ${model.bytes / (1024 * 1024)} MB · ${model.sha256.take(12)}…")
                        if (model.format == "litertlm") {
                            Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                                Button(onClick = { loadBestLocalModel(model) }) { Text("Auto best") }
                                OutlinedButton(onClick = { loadLocalModel(model, LocalAccelerator.CPU) }) { Text("CPU") }
                                OutlinedButton(onClick = { loadLocalModel(model, LocalAccelerator.GPU) }) { Text("GPU") }
                                OutlinedButton(onClick = { loadLocalModel(model, LocalAccelerator.NPU) }) { Text("NPU") }
                            }
                        } else if (model.format == "bin" && model.fileName.contains("whisper", ignoreCase = true)) {
                            Text("Input requirement: WAV · PCM 16-bit · mono · 16 kHz. Transcription runs offline on CPU.")
                            OutlinedButton(
                                onClick = {
                                    pendingWhisperModel = model
                                    whisperAudioPicker.launch("audio/wav")
                                },
                                enabled = !whisperBusy
                            ) { Text(if (whisperBusy) "Transcribing…" else "Choose audio and transcribe locally") }
                            if (whisperOutput.isNotBlank()) {
                                Text(whisperOutput, style = MaterialTheme.typography.bodySmall)
                            }
                        }
                    }
                }

                3 -> {
                    Text("Trend intelligence", style = MaterialTheme.typography.titleLarge)
                    Text("Discover live public trends while connected. Timestamped snapshots are cached for offline reference.")
                    OutlinedTextField(
                        value = trendRegion,
                        onValueChange = { trendRegion = it.uppercase().take(2) },
                        label = { Text("Country code (US, PK, GB)") },
                        modifier = Modifier.fillMaxWidth()
                    )
                    Button(onClick = {
                        status = "Fetching current public trend feed…"
                        CompletableFuture.supplyAsync { trendRepository.refresh(trendRegion) }
                            .whenComplete { snapshot, error ->
                                mainHandler.post {
                                    if (error != null) {
                                        status = "Trend refresh failed: " + (error.cause?.message ?: error.message)
                                        trendSnapshot = trendRepository.cached()
                                    } else {
                                        trendSnapshot = snapshot
                                        status = "Updated " + snapshot.items.size + " trends for " + snapshot.region
                                    }
                                }
                            }
                    }) { Text("Refresh live trends") }
                    trendSnapshot?.let { snapshot ->
                        MetricCard("Last refreshed", java.text.DateFormat.getDateTimeInstance().format(java.util.Date(snapshot.fetchedAt)) + " · " + snapshot.source + " · " + snapshot.region)
                        snapshot.items.forEachIndexed { index, item ->
                            MetricCard((index + 1).toString() + ". " + item.title, listOf(item.traffic, item.publishedAt).filter { it.isNotBlank() }.joinToString(" · "))
                            if (item.link.startsWith("https://")) {
                                OutlinedButton(onClick = {
                                    runCatching { context.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(item.link))) }
                                        .onFailure { status = "Cannot open trend source: " + it.message }
                                }) { Text("Open trend source") }
                            }
                        }
                    } ?: Text("No trend snapshot saved yet. Connect to the internet and refresh.")
                    Spacer(Modifier.height(12.dp))
                    Text("Publishing integrations", style = MaterialTheme.typography.titleMedium)
                    Text("Publishing will use official platform APIs and user-authorized accounts. Direct posting and analytics are not yet implemented.")
                    listOf("YouTube", "Instagram / Facebook", "TikTok", "LinkedIn", "X").forEach { provider ->
                        MetricCard(provider, "Official API adapter · not connected")
                    }
                }

                2 -> {
                    Text("Learning laboratory", style = MaterialTheme.typography.titleLarge)
                    Text("Every local text generation is recorded with model revision, prompt, hashes and project/source group.")
                    Spacer(Modifier.height(8.dp))
                    MetricCard("Captured results", learningResults.size.toString())
                    MetricCard("Training-eligible positive examples", learningStore.eligibleCount().toString())
                    Text("External training data · local import", style = MaterialTheme.typography.titleMedium)
                    Text("Import permitted Qwen/Wan-related or public datasets. Files stay on this device and are not trainable until you verify the exact license.")
                    OutlinedTextField(datasetModality, { datasetModality = it }, label = { Text("Modality: text / image / video / audio / motion") }, modifier = Modifier.fillMaxWidth())
                    OutlinedTextField(datasetSourceName, { datasetSourceName = it }, label = { Text("Dataset source name") }, modifier = Modifier.fillMaxWidth())
                    OutlinedTextField(datasetLicenseId, { datasetLicenseId = it }, label = { Text("Dataset license identifier") }, modifier = Modifier.fillMaxWidth())
                    Button(onClick = { datasetPicker.launch(arrayOf("*/*")) }) { Text("Import local dataset file") }
                    datasets.forEach { dataset ->
                        MetricCard(dataset.fileName, "${dataset.modality.uppercase()} · ${dataset.sourceName} · ${dataset.licenseId} · ${dataset.bytes / (1024 * 1024)} MB")
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Checkbox(
                                checked = dataset.trainingRightsGranted,
                                onCheckedChange = {
                                    datasetStore.setTrainingRights(dataset.id, it)
                                    datasets = datasetStore.list()
                                }
                            )
                            Text("I verified this dataset license permits model training")
                        }
                    }
                    Text("Imported corpora are registered with SHA-256 provenance. Category-specific trainers will consume them when their modality pipeline is implemented.")
                    Spacer(Modifier.height(12.dp))
                    Text("Rate each result. Enable training rights only after checking the exact model and output terms.")
                    MetricCard("Northstar text preference model", rankerStatus)
                    MetricCard("Motion model training", "Waiting for real, reviewed video-derived motion features")
                    Text(
                        "Motion model training is not enabled yet: the current Rust motion bootstrap uses synthetic test vectors. " +
                            "Northstar will train this category only after real reviewed motion features are extracted from local video outputs.",
                        style = MaterialTheme.typography.bodySmall
                    )

                    Button(onClick = {
                        rankerStatus = "Training small local preference model…"
                        CompletableFuture.supplyAsync {
                            textRanker.train(learningStore.trainingExamples())
                        }.whenComplete { report, error ->
                            mainHandler.post {
                                rankerStatus = if (error != null) {
                                    "Training failed: ${error.cause?.message ?: error.message}"
                                } else {
                                    "${report.message} Samples ${report.samples}; validation ${(report.validationAccuracy * 100).toInt()}%; baseline ${(report.majorityBaseline * 100).toInt()}%."
                                }
                            }
                        }
                    }) { Text("Train text preference model") }

                    learningResults.forEach { result ->
                        MetricCard("Result #${result.id} · ${result.task}", "${result.modelId} · rating: ${result.rating ?: "not reviewed"}")
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Checkbox(
                                checked = result.trainingRightsGranted,
                                onCheckedChange = {
                                    learningStore.setTrainingRights(result.id, it)
                                    learningResults = learningStore.recent()
                                    if (it && result.rating != null) attemptTextLearning()
                                }
                            )
                            Text("I verified training rights for this model/output")
                        }
                        Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                            (1..5).forEach { score ->
                                OutlinedButton(onClick = {
                                    learningStore.reviewResult(result.id, score, result.trainingRightsGranted)
                                    learningResults = learningStore.recent()
                                    if (result.trainingRightsGranted) attemptTextLearning()
                                }) { Text(score.toString()) }
                            }
                        }
                    }

                    OutlinedButton(onClick = {
                        val directory = java.io.File(context.filesDir, "training/snapshot")
                        runCatching {
                            val report = learningStore.exportTrainingSnapshot(directory)
                            val archive = createPortableTrainingArchive(
                                directory,
                                java.io.File(context.filesDir, "training/northstar-training-snapshot.zip")
                            )
                            report to archive
                        }.onSuccess { (report, archive) ->
                            status = "Snapshot: ${report.train} train / ${report.validation} validation / ${report.test} test / ${report.preference} preferences. " +
                                if (report.ready) "Ready for a category trainer." else "Collect more reviewed examples."
                            pendingTrainingArchive = archive
                            archiveExportPicker.launch("northstar-training-snapshot.zip")
                        }.onFailure { status = "Dataset build failed: ${it.message}" }
                    }) { Text("Build and export training snapshot") }
                    Text("The preference model is a small learned quality/ranking model; it does not alter Qwen's generative weights. Modality-specific generative trainers are added separately.")
                }
                5 -> {
                    val installedKokoroForStreamer = models.firstOrNull {
                        it.sha256.equals("259c9c8bc906d6078e4e0570421885dabb68b539c2f970fcbb890a58eeaf3e9c", ignoreCase = true)
                    }
                    Text("AI Streamer · Local presenter preview", style = MaterialTheme.typography.titleLarge)
                    Text("Build and test an autonomous host locally. AI inference and voice generation remain on this phone.")
                    PresenterAvatar(isSpeaking = streamerSpeaking, isLive = streamerSession, modifier = Modifier.align(Alignment.CenterHorizontally))
                    MetricCard("Session", if (streamerSession) "LOCAL PREVIEW ACTIVE" else "STOPPED")
                    MetricCard("AI brain", activeTextModel?.fileName ?: "No local language model loaded")
                    MetricCard("Voice", if (installedKokoroForStreamer != null) "Kokoro installed" else "Kokoro package not installed")
                    OutlinedTextField(streamerPersona, { streamerPersona = it }, label = { Text("Host personality") }, modifier = Modifier.fillMaxWidth(), minLines = 2)
                    OutlinedTextField(streamerTopic, { streamerTopic = it }, label = { Text("Show topic / next segment") }, modifier = Modifier.fillMaxWidth(), minLines = 2)
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Button(onClick = {
                            streamerSession = true
                            streamerStatus = "Local presenter session started. This is a preview, not an internet broadcast."
                            streamerPrefs.edit().putBoolean("session_requested", true).apply()
                        }, enabled = !streamerSession) { Text("Start presenter") }
                        OutlinedButton(onClick = {
                            autonomousShowDirector?.close()
                            autonomousShowDirector = null
                            autonomousShowRunning = false
                            streamerSession = false
                            streamerStatus = "Presenter session and autonomous show stopped."
                            streamerPrefs.edit().putBoolean("session_requested", false).apply()
                        }, enabled = streamerSession) { Text("Stop") }
                    }
                    MetricCard("Autonomous programme", if (autonomousShowRunning) "GENERATING SEGMENTS" else "STOPPED")
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Button(onClick = {
                            val voiceModel = installedKokoroForStreamer
                            if (activeTextModel == null) {
                                streamerStatus = "Load a local .litertlm language model before starting the autonomous show."
                            } else if (voiceModel == null) {
                                streamerStatus = "Install the verified Kokoro voice package before starting the spoken programme."
                            } else {
                                runCatching {
                                    autonomousShowDirector?.close()
                                    val director = AutonomousShowDirector(
                                        textRuntime = textRuntime,
                                        voiceRuntime = kokoroRuntime,
                                        voiceModel = voiceModel,
                                        speakerId = voiceSpeakerId,
                                        outputDirectory = java.io.File(context.filesDir, "streamer/programme"),
                                        onSegmentReady = { number, title, script, audio ->
                                            mainHandler.post {
                                                if (autonomousShowDirector?.isRunning() == true) {
                                                    streamerReply = script
                                                    streamerVoiceFile = audio
                                                    streamerHistory.add("Programme segment $number · $title\nHost: $script")
                                                    streamerPrefs.edit().putStringSet("history", streamerHistory.toSet()).apply()
                                                    streamerStatus = "Segment $number generated locally; playing voice and continuing the programme."
                                                    playStreamerAudio(audio)
                                                }
                                            }
                                        },
                                        onError = { message ->
                                            mainHandler.post {
                                                autonomousShowRunning = false
                                                streamerStatus = message
                                            }
                                        }
                                    )
                                    autonomousShowDirector = director
                                    director.start(streamerPersona, streamerTopic)
                                    autonomousShowRunning = true
                                    streamerStatus = if (streamerBroadcastRequested) {
                                        "Autonomous programme started; generated speech is routed to the active RTMP session."
                                    } else {
                                        "Autonomous local programme started. Start RTMP broadcast separately to send it online."
                                    }
                                }.onFailure {
                                    autonomousShowRunning = false
                                    streamerStatus = "Could not start autonomous programme: ${it.message}"
                                }
                            }
                        }, enabled = streamerSession && !autonomousShowRunning && !streamerBusy) {
                            Text("Start autonomous show")
                        }
                        OutlinedButton(onClick = {
                            autonomousShowDirector?.close()
                            autonomousShowDirector = null
                            autonomousShowRunning = false
                            streamerStatus = "Autonomous programme stopped."
                        }, enabled = autonomousShowRunning) { Text("Stop show") }
                    }
                    OutlinedTextField(
                        value = streamerRtmpUrl,
                        onValueChange = { streamerRtmpUrl = it },
                        label = { Text("RTMP / RTMPS URL + stream key") },
                        visualTransformation = PasswordVisualTransformation(),
                        modifier = Modifier.fillMaxWidth(),
                        singleLine = true
                    )
                    Text("The stream URL/key is used only for this session and is not saved in Northstar. The outgoing video is a locally rendered animated host; generated Kokoro speech is sent as RTMP audio.", style = MaterialTheme.typography.bodySmall)
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Button(onClick = {
                            val endpoint = streamerRtmpUrl.trim()
                            if (!StreamerProtocol.isValidEndpoint(endpoint)) {
                                streamerStatus = "Enter a complete rtmp:// or rtmps:// destination including its stream key."
                            } else {
                                runCatching {
                                    val intent = Intent(context, StreamerBroadcastService::class.java).apply {
                                        action = StreamerBroadcastService.ACTION_START
                                        putExtra(StreamerBroadcastService.EXTRA_ENDPOINT, endpoint)
                                    }
                                    context.startForegroundService(intent)
                                    streamerBroadcastRequested = true
                                    streamerStatus = "RTMP broadcast service requested. Check the persistent notification for connection status."
                                }.onFailure { streamerStatus = "Could not start RTMP service: ${it.message}" }
                            }
                        }, enabled = !streamerBroadcastRequested) { Text("Start RTMP broadcast") }
                        OutlinedButton(onClick = {
                            context.startService(Intent(context, StreamerBroadcastService::class.java).apply {
                                action = StreamerBroadcastService.ACTION_STOP
                            })
                            streamerBroadcastRequested = false
                            streamerStatus = "RTMP broadcast stop requested."
                        }, enabled = streamerBroadcastRequested) { Text("Stop broadcast") }
                    }
                    OutlinedTextField(streamerChatInput, { streamerChatInput = it }, label = { Text("Viewer message / instruction") }, modifier = Modifier.fillMaxWidth(), minLines = 2)
                    Button(onClick = {
                        val message = streamerChatInput.trim().ifBlank { streamerTopic.trim() }
                        if (activeTextModel == null) {
                            streamerStatus = "Load a local .litertlm model in Models before asking the host to respond."
                        } else {
                            val prompt = "You are the on-camera host for Northstar's livestream. Personality: $streamerPersona. Current show topic: $streamerTopic. Viewer message: $message. Reply naturally as spoken dialogue in 2 to 5 short sentences. Be engaging, ask one useful follow-up when appropriate. Never invent current facts or claim to see live chat beyond the supplied message. Output only the host's spoken words."
                            streamerBusy = true
                            streamerStatus = "Generating host response on-device…"
                            textRuntime.generate(prompt).whenComplete { answer, error ->
                                mainHandler.post {
                                    if (error != null) {
                                        streamerBusy = false
                                        streamerStatus = "Local AI response failed: ${error.cause?.message ?: error.message}"
                                    } else {
                                        streamerReply = answer.trim()
                                        streamerHistory.add("Viewer: $message\nHost: $streamerReply")
                                        streamerPrefs.edit().putStringSet("history", streamerHistory.toSet()).apply()
                                        streamerChatInput = ""
                                        if (installedKokoroForStreamer != null && streamerReply.isNotBlank()) {
                                            val voiceFile = java.io.File(context.filesDir, "streamer/host-${System.currentTimeMillis()}.wav")
                                            kokoroRuntime.generate(installedKokoroForStreamer, streamerReply, voiceSpeakerId, voiceFile)
                                                .whenComplete { file, voiceError ->
                                                    mainHandler.post {
                                                        streamerBusy = false
                                                        if (voiceError == null) {
                                                            streamerVoiceFile = file
                                                            streamerStatus = "AI host response generated locally; playing the spoken reply."
                                                            playStreamerAudio(file)
                                                        } else streamerStatus = "Text response ready; voice failed: ${voiceError.cause?.message ?: voiceError.message}"
                                                    }
                                                }
                                        } else {
                                            streamerBusy = false
                                            streamerStatus = "Host dialogue generated locally. Install Kokoro to enable speech."
                                        }
                                    }
                                }
                            }
                        }
                    }, enabled = streamerSession && !streamerBusy && (streamerChatInput.isNotBlank() || streamerTopic.isNotBlank())) {
                        Text(if (streamerBusy) "Thinking / speaking…" else "Ask AI host to respond")
                    }
                    streamerReply.takeIf { it.isNotBlank() }?.let { MetricCard("Latest host dialogue", it) }
                    streamerVoiceFile?.let { file ->
                        OutlinedButton(onClick = {
                            playStreamerAudio(file)
                            streamerStatus = "Playing generated host speech."
                        }) { Text("Play host voice") }
                    }
                    Text(streamerStatus, style = MaterialTheme.typography.bodySmall)
                    Text("Recent local conversation", style = MaterialTheme.typography.titleMedium)
                    if (streamerHistory.isEmpty()) Text("Viewer messages and host replies will appear here.")
                    streamerHistory.takeLast(10).asReversed().forEach { MetricCard("Session dialogue", it) }
                    Text("The autonomous director generates one spoken segment at a time, waits for the WAV duration, then continues with a rotating programme structure. It does not yet ingest live platform chat or verify current facts online. RTMP and long-running background reliability still require physical-device testing.", style = MaterialTheme.typography.bodySmall)
                }
                4 -> {
                    Text("Kokoro · Offline neural voice", style = MaterialTheme.typography.titleLarge)
                    Text("Generate narration on this phone with the downloaded INT8 model. No cloud voice API is used.")
                    Spacer(Modifier.height(8.dp))
                    val installedKokoro = models.firstOrNull {
                        it.sha256.equals("259c9c8bc906d6078e4e0570421885dabb68b539c2f970fcbb890a58eeaf3e9c", ignoreCase = true)
                    }
                    if (installedKokoro == null) {
                        MetricCard("Kokoro voice model not installed", "Open Models and download Kokoro 82M INT8 · Multilingual voice. The package is about 140 MiB.")
                    } else {
                        Text("Kokoro package installed and checksum verified", color = MaterialTheme.colorScheme.primary)
                    }
                    OutlinedTextField(
                        value = voiceText,
                        onValueChange = { voiceText = it },
                        label = { Text("Voiceover script") },
                        modifier = Modifier.fillMaxWidth(),
                        minLines = 4,
                        maxLines = 8
                    )
                    OutlinedTextField(
                        value = voiceSpeakerId.toString(),
                        onValueChange = { voiceSpeakerId = it.toIntOrNull()?.coerceIn(0, 102) ?: 0 },
                        label = { Text("Speaker ID (0–102)") },
                        modifier = Modifier.fillMaxWidth()
                    )
                    Button(
                        onClick = {
                            val output = java.io.File(
                                context.filesDir,
                                "voiceovers/kokoro-" + System.currentTimeMillis() + ".wav"
                            )
                            voiceBusy = true
                            voiceStatus = "Generating voice locally on CPU…"
                            kokoroRuntime.generate(installedKokoro!!, voiceText, voiceSpeakerId, output)
                                .whenComplete { file, error ->
                                    mainHandler.post {
                                        voiceBusy = false
                                        if (error != null) {
                                            voiceStatus = "Voice generation failed: " + (error.cause?.message ?: error.message)
                                        } else {
                                            voiceOutputFile = file
                                            voiceStatus = "Voiceover generated and saved locally: " + file.name
                                        }
                                    }
                                }
                        },
                        enabled = installedKokoro != null && voiceText.isNotBlank() && !voiceBusy
                    ) { Text(if (voiceBusy) "Generating…" else "Generate voiceover") }
                    Text(voiceStatus, style = MaterialTheme.typography.bodySmall)
                    voiceOutputFile?.let { file ->
                        OutlinedButton(onClick = {
                            runCatching {
                                val player = MediaPlayer()
                                player.setDataSource(file.absolutePath)
                                player.setOnCompletionListener { it.release() }
                                player.prepare()
                                player.start()
                                voiceStatus = "Playing generated voiceover"
                            }.onFailure { voiceStatus = "Playback failed: " + it.message }
                        }) { Text("Play generated WAV") }
                        Text("Saved in Northstar app storage: " + file.absolutePath, style = MaterialTheme.typography.bodySmall)
                    }
                }
            }
        }
    }
}

/** Exports portable JSONL splits plus verified output files, without private absolute paths. */
private fun createPortableTrainingArchive(directory: java.io.File, archive: java.io.File): java.io.File {
    val splitNames = listOf("train.jsonl", "validation.jsonl", "test.jsonl", "preference.jsonl")
    val rewritten = linkedMapOf<String, String>()
    val outputs = linkedMapOf<String, java.io.File>()
    splitNames.forEach { name ->
        val source = java.io.File(directory, name)
        val lines = if (source.isFile) source.readLines() else emptyList()
        rewritten[name] = lines.filter { it.isNotBlank() }.joinToString("\n", postfix = if (lines.isEmpty()) "" else "\n") { line ->
            val item = org.json.JSONObject(line)
            val original = java.io.File(item.getString("output_path"))
            val expectedHash = item.getString("output_sha256")
            require(original.isFile) { "Training output missing: $expectedHash" }
            val actualHash = MessageDigest.getInstance("SHA-256").digest(original.readBytes())
                .joinToString("") { "%02x".format(it) }
            require(actualHash == expectedHash) { "Training output hash mismatch: $expectedHash" }
            outputs[expectedHash] = original
            item.put("output_path", "outputs/$expectedHash.txt")
            item.toString()
        }
    }
    archive.parentFile?.mkdirs()
    java.util.zip.ZipOutputStream(archive.outputStream().buffered()).use { zip ->
        rewritten.forEach { (name, content) ->
            zip.putNextEntry(java.util.zip.ZipEntry(name))
            zip.write(content.toByteArray(Charsets.UTF_8))
            zip.closeEntry()
        }
        outputs.forEach { (hash, file) ->
            zip.putNextEntry(java.util.zip.ZipEntry("outputs/$hash.txt"))
            file.inputStream().buffered().use { it.copyTo(zip) }
            zip.closeEntry()
        }
        val manifest = org.json.JSONObject().apply {
            put("schema_version", 1)
            put("generated_at", System.currentTimeMillis())
            put("split_files", org.json.JSONArray(splitNames))
            put("verified_output_files", outputs.size)
            put("output_hash_algorithm", "SHA-256")
        }
        zip.putNextEntry(java.util.zip.ZipEntry("manifest.json"))
        zip.write(manifest.toString(2).toByteArray(Charsets.UTF_8))
        zip.closeEntry()
    }
    return archive
}


private fun sha256Hex(bytes: ByteArray): String =
    MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }

@Composable
private fun MetricCard(title: String, value: String) {
    Card(Modifier.fillMaxWidth().padding(vertical = 3.dp)) {
        Column(Modifier.padding(12.dp)) {
            Text(title, style = MaterialTheme.typography.labelMedium)
            Text(value, style = MaterialTheme.typography.bodyLarge)
        }
    }
}
