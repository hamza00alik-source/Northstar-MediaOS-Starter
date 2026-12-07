package ai.northstar.mediaos

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.compose.setContent
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.Checkbox
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent { NorthstarApp() }
    }
}

@Composable
private fun NorthstarApp() {
    val context = LocalContext.current
    val device = remember(context) { DeviceProfile.detect(context) }
    var activeScreen by remember { mutableStateOf("Home") }

    MaterialTheme {
        Surface(modifier = Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {
            Column(Modifier.fillMaxSize()) {
                Column(Modifier.padding(horizontal = 18.dp, vertical = 14.dp)) {
                    Text("NORTHSTAR", style = MaterialTheme.typography.labelLarge, color = MaterialTheme.colorScheme.primary)
                    Text("MediaOS", style = MaterialTheme.typography.headlineLarge)
                    Text("Your local-first AI media company", style = MaterialTheme.typography.bodyMedium)
                    Spacer(Modifier.height(12.dp))
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        listOf("Home", "Studio", "Models", "MiniLab").forEach { screen ->
                            if (activeScreen == screen) {
                                Button(onClick = { activeScreen = screen }) { Text(screen) }
                            } else {
                                OutlinedButton(onClick = { activeScreen = screen }) { Text(screen) }
                            }
                        }
                    }
                }
                when (activeScreen) {
                    "Studio" -> CreativeStudioScreen()
                    "Models" -> ModelCenterScreen(device)
                    "MiniLab" -> MiniLabScreen()
                    else -> HomeScreen(device, onOpenModels = { activeScreen = "Models" }, onOpenMiniLab = { activeScreen = "MiniLab" }, onOpenStudio = { activeScreen = "Studio" })
                }
            }
        }
    }
}


private data class StudioProject(val id: Long, val title: String, val brief: String, val audience: String, val platform: String, val script: String, val storyboard: String, val updatedAt: Long)

private object StudioProjectStore {
    private const val PREFS = "northstar_studio_projects"
    private const val KEY = "projects"
    fun load(context: android.content.Context): List<StudioProject> {
        val raw = context.getSharedPreferences(PREFS, android.content.Context.MODE_PRIVATE).getString(KEY, "[]") ?: "[]"
        val array = org.json.JSONArray(raw)
        return (0 until array.length()).mapNotNull { i -> runCatching {
            val o = array.getJSONObject(i)
            StudioProject(o.getLong("id"), o.getString("title"), o.getString("brief"), o.getString("audience"), o.getString("platform"), o.getString("script"), o.getString("storyboard"), o.getLong("updatedAt"))
        }.getOrNull() }.sortedByDescending { it.updatedAt }
    }
    fun save(context: android.content.Context, project: StudioProject) {
        val all = (load(context).filterNot { it.id == project.id } + project).sortedByDescending { it.updatedAt }
        val array = org.json.JSONArray()
        all.forEach { p -> array.put(org.json.JSONObject().apply {
            put("id", p.id); put("title", p.title); put("brief", p.brief); put("audience", p.audience)
            put("platform", p.platform); put("script", p.script); put("storyboard", p.storyboard); put("updatedAt", p.updatedAt)
        }) }
        check(context.getSharedPreferences(PREFS, android.content.Context.MODE_PRIVATE).edit().putString(KEY, array.toString()).commit()) { "Could not save project." }
    }
    fun delete(context: android.content.Context, id: Long) {
        val array = org.json.JSONArray()
        load(context).filterNot { it.id == id }.forEach { p -> array.put(org.json.JSONObject().apply {
            put("id", p.id); put("title", p.title); put("brief", p.brief); put("audience", p.audience)
            put("platform", p.platform); put("script", p.script); put("storyboard", p.storyboard); put("updatedAt", p.updatedAt)
        }) }
        check(context.getSharedPreferences(PREFS, android.content.Context.MODE_PRIVATE).edit().putString(KEY, array.toString()).commit()) { "Could not delete project." }
    }
    fun exportJson(context: android.content.Context): String {
        val projects = org.json.JSONArray()
        load(context).forEach { p -> projects.put(org.json.JSONObject().apply {
            put("id", p.id); put("title", p.title); put("brief", p.brief); put("audience", p.audience)
            put("platform", p.platform); put("script", p.script); put("storyboard", p.storyboard); put("updatedAt", p.updatedAt)
        }) }
        return org.json.JSONObject().put("schemaVersion", 1).put("projects", projects).toString(2)
    }
    fun importJson(context: android.content.Context, raw: String): Int {
        require(raw.toByteArray(Charsets.UTF_8).size <= 5 * 1024 * 1024) { "Backup exceeds the 5 MB limit." }
        val root = org.json.JSONObject(raw)
        require(root.optInt("schemaVersion", -1) == 1) { "Unsupported backup version." }
        val source = root.getJSONArray("projects")
        require(source.length() <= 1000) { "Backup contains too many projects." }
        val restored = LinkedHashMap<Long, StudioProject>()
        load(context).forEach { restored[it.id] = it }
        var importedCount = 0
        for (i in 0 until source.length()) {
            val o = source.getJSONObject(i)
            val id = o.getLong("id")
            val title = o.getString("title").trim()
            require(title.isNotBlank() && title.length <= 200) { "A project has an invalid title." }
            val project = StudioProject(
                id, title, o.optString("brief"), o.optString("audience", "General audience"),
                o.optString("platform", "Instagram Reels"), o.optString("script"),
                o.optString("storyboard"), o.optLong("updatedAt", id)
            )
            restored[id] = project
            importedCount++
        }
        val array = org.json.JSONArray()
        restored.values.sortedByDescending { it.updatedAt }.forEach { p -> array.put(org.json.JSONObject().apply {
            put("id", p.id); put("title", p.title); put("brief", p.brief); put("audience", p.audience)
            put("platform", p.platform); put("script", p.script); put("storyboard", p.storyboard); put("updatedAt", p.updatedAt)
        }) }
        check(context.getSharedPreferences(PREFS, android.content.Context.MODE_PRIVATE).edit().putString(KEY, array.toString()).commit()) { "Could not restore projects." }
        return importedCount
    }
}

private fun refreshProjectsAfterBackup(context: android.content.Context, update: (List<StudioProject>) -> Unit) {
    update(StudioProjectStore.load(context))
}

@Composable
private fun CreativeStudioScreen() {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var projects by remember { mutableStateOf(StudioProjectStore.load(context)) }
    var backupMessage by remember { mutableStateOf("Back up your saved Studio projects to a file you control.") }
    val exportBackup = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("application/json")) { uri ->
        if (uri != null) runCatching {
            context.contentResolver.openOutputStream(uri)?.use { it.write(StudioProjectStore.exportJson(context).toByteArray(Charsets.UTF_8)) }
                ?: error("Could not create backup file.")
        }.onSuccess { backupMessage = "Studio backup exported successfully." }
            .onFailure { backupMessage = it.message ?: "Backup export failed." }
    }
    val importBackup = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) scope.launch {
            val result = withContext(Dispatchers.IO) {
                runCatching {
                    val raw = context.contentResolver.openInputStream(uri)?.use { input ->
                        val output = java.io.ByteArrayOutputStream()
                        val buffer = ByteArray(8192)
                        var total = 0
                        while (true) {
                            val count = input.read(buffer)
                            if (count < 0) break
                            total += count
                            require(total <= 5 * 1024 * 1024) { "Backup exceeds the 5 MB limit." }
                            output.write(buffer, 0, count)
                        }
                        output.toString("UTF-8")
                    } ?: error("Could not read backup file.")
                    StudioProjectStore.importJson(context, raw)
                }
            }
            result.onSuccess { count ->
                refreshProjectsAfterBackup(context) { projects = it }
                backupMessage = "Imported $count projects. Existing projects were preserved; matching IDs were updated."
            }.onFailure { backupMessage = it.message ?: "Backup restore failed." }
        }
    }
    var title by remember { mutableStateOf("") }
    var brief by remember { mutableStateOf("") }
    var audience by remember { mutableStateOf("General audience") }
    var platform by remember { mutableStateOf("Instagram Reels") }
    var script by remember { mutableStateOf("") }
    var storyboard by remember { mutableStateOf("") }
    var message by remember { mutableStateOf("Create a brief and storyboard. Projects are stored locally on this phone.") }
    var selectedId by remember { mutableStateOf<Long?>(null) }
    fun refresh() { projects = StudioProjectStore.load(context) }
    // Refresh after an import without touching any unrelated app preferences or files.
    fun buildStoryboard(): String {
        val subject = brief.trim().ifBlank { title.trim().ifBlank { "your product" } }
        return listOf(
            "SHOT 1 · HOOK (0–3s)\nVisual: Close-up reveal of $subject.\nText: Stop scrolling — discover something different.\nCamera: Fast push-in.",
            "SHOT 2 · PROOF (3–8s)\nVisual: Show the product, material or process clearly.\nText: Quality starts at the source.\nCamera: Detail shots with natural movement.",
            "SHOT 3 · VALUE (8–15s)\nVisual: Demonstrate a practical benefit for $audience.\nText: Made to meet real-world needs.\nCamera: Medium shot with supporting details.",
            "SHOT 4 · CALL TO ACTION (15–20s)\nVisual: Product hero frame with brand space.\nText: Message us to learn more.\nCamera: Slow pull-back."
        ).joinToString("\n\n")
    }
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(18.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        Text("Creative Studio", style = MaterialTheme.typography.headlineSmall)
        Text("Offline campaign workspace. Drafts and projects persist on this device.", style = MaterialTheme.typography.bodySmall)
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            OutlinedButton(onClick = { exportBackup.launch("northstar-studio-backup.json") }) { Text("Export backup") }
            OutlinedButton(onClick = { importBackup.launch(arrayOf("application/json", "text/*")) }) { Text("Import backup") }
        }
        Text(backupMessage, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.secondary)
        OutlinedTextField(value = title, onValueChange = { title = it }, label = { Text("Project name") }, modifier = Modifier.fillMaxWidth(), singleLine = true)
        OutlinedTextField(value = brief, onValueChange = { brief = it }, label = { Text("Product / campaign brief") }, modifier = Modifier.fillMaxWidth(), minLines = 3)
        OutlinedTextField(value = audience, onValueChange = { audience = it }, label = { Text("Target audience") }, modifier = Modifier.fillMaxWidth(), singleLine = true)
        OutlinedTextField(value = platform, onValueChange = { platform = it }, label = { Text("Target platform") }, modifier = Modifier.fillMaxWidth(), singleLine = true)
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button(onClick = {
                if (brief.isBlank() && title.isBlank()) message = "Enter a project name or brief first."
                else {
                    storyboard = buildStoryboard()
                    script = "HOOK: Discover ${title.ifBlank { "this product" }}.\n\nVALUE: ${brief.ifBlank { "Show what makes this product useful and distinctive." }}\n\nCALL TO ACTION: Message us to discuss details."
                    message = "Starter script and four-shot storyboard created. Review and edit before publishing."
                }
            }) { Text("Build storyboard") }
            OutlinedButton(onClick = {
                title = ""; brief = ""; audience = "General audience"; platform = "Instagram Reels"
                script = ""; storyboard = ""; selectedId = null; message = "New project form cleared."
            }) { Text("New") }
        }
        if (script.isNotBlank()) {
            Text("Draft script", style = MaterialTheme.typography.titleMedium)
            OutlinedTextField(value = script, onValueChange = { script = it }, modifier = Modifier.fillMaxWidth(), minLines = 4)
        }
        if (storyboard.isNotBlank()) {
            Text("Multi-shot storyboard", style = MaterialTheme.typography.titleMedium)
            OutlinedTextField(value = storyboard, onValueChange = { storyboard = it }, modifier = Modifier.fillMaxWidth(), minLines = 10)
        }
        Button(onClick = {
            if (title.isBlank()) message = "Give this project a name before saving."
            else try {
                val id = selectedId ?: System.currentTimeMillis()
                StudioProjectStore.save(context, StudioProject(id, title.trim(), brief, audience, platform, script, storyboard, System.currentTimeMillis()))
                selectedId = id; refresh(); message = "Project saved on this device."
            } catch (e: Exception) { message = e.message ?: "Save failed." }
        }, enabled = title.isNotBlank()) { Text("Save project") }
        Text(message, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.primary)
        Text("Saved projects (${projects.size})", style = MaterialTheme.typography.titleMedium)
        if (projects.isEmpty()) Text("No saved projects yet.")
        projects.forEach { p ->
            Card(modifier = Modifier.fillMaxWidth(), shape = RoundedCornerShape(14.dp)) {
                Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Text(p.title, style = MaterialTheme.typography.titleMedium)
                    Text("${p.platform} · ${java.text.DateFormat.getDateTimeInstance().format(java.util.Date(p.updatedAt))}", style = MaterialTheme.typography.bodySmall)
                    Text(p.brief, style = MaterialTheme.typography.bodySmall, maxLines = 2)
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        OutlinedButton(onClick = {
                            selectedId = p.id; title = p.title; brief = p.brief; audience = p.audience
                            platform = p.platform; script = p.script; storyboard = p.storyboard
                            message = "Project loaded. Edit and save to update it."
                        }) { Text("Open") }
                        OutlinedButton(onClick = {
                            StudioProjectStore.delete(context, p.id); refresh()
                            if (selectedId == p.id) selectedId = null
                        }) { Text("Delete") }
                    }
                }
            }
        }
    }
}

@Composable
private fun HomeScreen(
    device: DeviceProfile,
    onOpenModels: () -> Unit,
    onOpenMiniLab: () -> Unit,
    onOpenStudio: () -> Unit
) {
    Column(
        modifier = Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(horizontal = 18.dp),
        verticalArrangement = Arrangement.spacedBy(12.dp)
    ) {
        Card(shape = RoundedCornerShape(20.dp), colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.primaryContainer)) {
            Column(Modifier.padding(18.dp)) {
                Text("Studio workspace", style = MaterialTheme.typography.titleLarge)
                Spacer(Modifier.height(6.dp))
                Text("Plan campaigns, create multi-shot stories, produce media and prepare platform-ready exports.")
                Spacer(Modifier.height(12.dp))
                Text("Studio workflow is being connected to local model runtimes.", style = MaterialTheme.typography.bodySmall)
            }
        }
        Text("Company modules", style = MaterialTheme.typography.titleMedium)
        ModuleCard("Research Desk", "Live trends, sources, competitor research and fact checks", "Planned")
        ModuleCard("Creative Studio", "Create and save campaign briefs, scripts and multi-shot storyboards", "Open Studio", onOpenStudio)
        ModuleCard("Publishing", "Platform connections, schedules, captions and upload status", "Not connected")
        ModuleCard("Analytics", "Campaign results, performance and recommendations", "Not connected")
        ModuleCard("Model Center", "Compatible model families, installation and storage", "Open Models", onOpenModels)
        ModuleCard("MiniLab", "Approved data, local training, evaluation and model versions", "Open MiniLab", onOpenMiniLab)
        Text("Device-first AI", style = MaterialTheme.typography.titleMedium)
        Text("Models run on this device. Internet is used for research, model downloads and platform connections—not cloud inference.")
        DeviceProfileCard(device)
        Spacer(Modifier.height(16.dp))
    }
}

private suspend fun downloadAndVerifyPack(
    entry: VerifiedModelPack,
    manager: ModelPackManager,
    onStatus: (ModelDownloadStatus) -> Unit
): String {
    withContext(Dispatchers.IO) { manager.enqueue(entry.pack) }
    while (true) {
        val current = withContext(Dispatchers.IO) { manager.status(entry.pack) }
        onStatus(current)
        when (current.state) {
            ModelDownloadState.VERIFYING -> {
                withContext(Dispatchers.IO) { manager.verifyAndInstall(entry.pack) }
                val installed = withContext(Dispatchers.IO) { manager.status(entry.pack) }
                onStatus(installed)
                return if (installed.state == ModelDownloadState.INSTALLED) {
                    "${entry.pack.id} downloaded and SHA-256 verified."
                } else {
                    "Model file downloaded but installation verification is incomplete."
                }
            }
            ModelDownloadState.INSTALLED -> return "${entry.pack.id} is installed and verified."
            ModelDownloadState.FAILED -> return current.message.ifBlank { "Model download failed." }
            ModelDownloadState.MISSING -> return current.message.ifBlank { "Model download record is missing." }
            else -> delay(900)
        }
    }
}

@Composable
private fun ModelCenterScreen(device: DeviceProfile) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    val manager = remember(context) { ModelPackManager(context) }
    val preferences = remember(context) {
        context.getSharedPreferences("northstar_model_center", android.content.Context.MODE_PRIVATE)
    }
    var loading by remember { mutableStateOf(false) }
    var message by remember {
        mutableStateOf(
            if (BuildConfig.MODEL_CATALOG_URL.isBlank()) {
                "Loading built-in free model catalogue…"
            } else {
                "Checking the signed online catalogue…"
            }
        )
    }
    var verifiedPacks by remember { mutableStateOf<List<VerifiedModelPack>>(emptyList()) }
    var inferencePrompt by remember { mutableStateOf("Write one short creative campaign idea for a small business.") }
    var inferenceMessage by remember { mutableStateOf("Install a verified ChatML GGUF pack, then enter a prompt to run it locally.") }
    var inferenceRunning by remember { mutableStateOf(false) }
    val localRuntimeInfo = remember { NorthstarLlamaRuntime.engineInfo() }
    var onnxInspectionMessage by remember { mutableStateOf("ONNX specialists can be inspected when a signed ONNX pack is installed.") }
    var onnxInspecting by remember { mutableStateOf(false) }
    val statuses = remember { mutableStateMapOf<String, ModelDownloadStatus>() }

    suspend fun refreshCatalogue() {
        if (loading) return
        loading = true
        message = if (BuildConfig.MODEL_CATALOG_URL.isBlank()) "Loading built-in verified model catalogue…" else "Fetching and verifying signed online catalogue…"
        try {
            val found = withContext(Dispatchers.IO) { ModelCatalogRepository.fetchVerified() }
            verifiedPacks = found
            statuses.clear()
            found.forEach { entry ->
                statuses[entry.pack.id] = withContext(Dispatchers.IO) { manager.status(entry.pack) }
            }

            val starter = found.singleOrNull { it.autoInstallOnFirstLaunch }
            if (starter != null) {
                val existing = statuses[starter.pack.id]
                if (existing?.state == ModelDownloadState.INSTALLED) {
                    preferences.edit().putBoolean("starter_model_installed", true).apply()
                } else if (preferences.getBoolean("starter_model_installed", false)) {
                    message = "Starter model was previously installed. Optional packs remain available below."
                } else if (existing != null && existing.state in setOf(
                        ModelDownloadState.QUEUED,
                        ModelDownloadState.RUNNING,
                        ModelDownloadState.PAUSED,
                        ModelDownloadState.VERIFYING
                    )
                ) {
                    message = "The compatible starter model is already downloading or being verified."
                } else if (device.totalRamMb < starter.minimumRamMb ||
                    device.freeStorageMb < starter.minimumFreeStorageMb
                ) {
                    message = "Starter model not auto-downloaded: this device needs at least ${starter.minimumRamMb} MB RAM and ${starter.minimumFreeStorageMb} MB free storage. You can review compatible packs below."
                } else {
                    message = "Downloading the compatible starter language model…"
                    message = downloadAndVerifyPack(starter, manager) { statuses[starter.pack.id] = it }
                    if (statuses[starter.pack.id]?.state == ModelDownloadState.INSTALLED) {
                        preferences.edit().putBoolean("starter_model_installed", true).apply()
                    }
                }
            } else if (found.isEmpty()) {
                message = "Signature verified, but no packs match this device's Android version and ABI."
            } else {
                message = "${found.size} signed, compatible model pack(s) verified."
            }
        } catch (error: Exception) {
            message = error.message ?: "Catalogue verification failed."
        } finally {
            loading = false
        }
    }

    LaunchedEffect(Unit) { refreshCatalogue() }

    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(horizontal = 18.dp, vertical = 4.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        item {
            Text("Model Center", style = MaterialTheme.typography.headlineSmall)
            Text("Device profile: ${device.tier}", style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.primary)
            Text("Language runtime: $localRuntimeInfo", style = MaterialTheme.typography.bodySmall)
            Text("Specialist runtime: ${NorthstarOnnxRuntime.engineInfo()}", style = MaterialTheme.typography.bodySmall)
            Text(onnxInspectionMessage, style = MaterialTheme.typography.bodySmall)
            OutlinedTextField(
                value = inferencePrompt,
                onValueChange = { inferencePrompt = it },
                label = { Text("Prompt for your local AI model") },
                modifier = Modifier.fillMaxWidth(),
                minLines = 3
            )
            Text("This runs on your phone after a model is installed. It does not use cloud inference.", style = MaterialTheme.typography.bodySmall)
            Text(inferenceMessage, style = MaterialTheme.typography.bodySmall)
            if (inferenceRunning) LinearProgressIndicator(modifier = Modifier.fillMaxWidth())
            Spacer(Modifier.height(4.dp))
            Card(shape = RoundedCornerShape(16.dp), colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.secondaryContainer)) {
                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Text("Trusted model catalogue", style = MaterialTheme.typography.titleMedium)
                    Text(if (BuildConfig.MODEL_CATALOG_URL.isBlank()) "This build includes a source-pinned Qwen starter pack. Its downloaded file is checked against a pinned SHA-256 digest before use." else "Online packs must pass the public-key signature check. Every downloaded file is checked against its declared size and SHA-256.")
                    Text(message, style = MaterialTheme.typography.bodySmall)
                    if (loading) LinearProgressIndicator(modifier = Modifier.fillMaxWidth())
                    Button(
                        onClick = { scope.launch { refreshCatalogue() } },
                        enabled = !loading
                    ) {
                        Text(if (loading) "Checking…" else "Refresh model catalogue")
                    }
                    if (BuildConfig.MODEL_CATALOG_URL.isBlank()) {
                        Text("Built-in packs: Qwen3 0.6B Q3_K_M (~414 MB) and SmolLM2 360M Q4_K_M (~271 MB), both Apache-2.0. Qwen is the only first-launch automatic download; SmolLM2 is optional.", style = MaterialTheme.typography.bodySmall)
                    }
                }
            }
            Spacer(Modifier.height(8.dp))
            Text("Verified compatible packs", style = MaterialTheme.typography.titleMedium)
        }

        items(verifiedPacks, key = { it.pack.id }) { entry ->
            val status = statuses[entry.pack.id]
            Card(modifier = Modifier.fillMaxWidth(), shape = RoundedCornerShape(16.dp)) {
                Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Text(entry.pack.id, style = MaterialTheme.typography.titleMedium)
                    Text("Family: ${entry.family} · Version: ${entry.pack.version}", style = MaterialTheme.typography.bodySmall)
                    Text("Licence: ${entry.licenseId}", style = MaterialTheme.typography.bodySmall)
                    Text("Size: ${if (entry.pack.expectedBytes > 0L) "${entry.pack.expectedBytes / (1024 * 1024)} MB" else "about 414 MB (exact size checked by SHA-256)"} · ABI: ${entry.supportedAbis.joinToString().ifBlank { "Any supported ABI" }}", style = MaterialTheme.typography.bodySmall)
                    Text("Type: ${entry.modality} · Format: ${entry.format} · Runtime: ${entry.runtime}", style = MaterialTheme.typography.bodySmall)
                    Text("RAM: minimum ${entry.minimumRamMb} MB · recommended ${entry.recommendedRamMb} MB · free storage: ${entry.minimumFreeStorageMb} MB", style = MaterialTheme.typography.bodySmall)
                    val ramCompatible = device.totalRamMb >= entry.minimumRamMb
                    val storageCompatible = device.freeStorageMb >= entry.minimumFreeStorageMb
                    val deviceCompatible = ramCompatible && storageCompatible
                    Text(
                        when {
                            !ramCompatible -> "Not suitable: this device has ${device.totalRamMb} MB total RAM."
                            !storageCompatible -> "Not enough free storage: ${device.freeStorageMb} MB available."
                            device.totalRamMb < entry.recommendedRamMb -> "Compatible, but below recommended RAM."
                            else -> "Device resource requirements met."
                        },
                        style = MaterialTheme.typography.bodySmall,
                        color = if (deviceCompatible) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.error
                    )
                    Text("Licence details: ${entry.licenseUrl}", style = MaterialTheme.typography.bodySmall)
                    Text(
                        status?.let { "${it.state} · ${it.progressPercent}%" } ?: "Not downloaded",
                        style = MaterialTheme.typography.labelMedium,
                        color = MaterialTheme.colorScheme.primary
                    )
                    if (status != null && status.state in setOf(ModelDownloadState.QUEUED, ModelDownloadState.RUNNING, ModelDownloadState.PAUSED)) {
                        LinearProgressIndicator(
                            progress = { status.progressPercent / 100f },
                            modifier = Modifier.fillMaxWidth()
                        )
                        OutlinedButton(
                            onClick = {
                                scope.launch {
                                    withContext(Dispatchers.IO) { manager.remove(entry.pack) }
                                    statuses[entry.pack.id] = ModelDownloadStatus(
                                        entry.pack.id, null, ModelDownloadState.MISSING, message = "Download cancelled"
                                    )
                                }
                            }
                        ) { Text("Cancel download") }
                    } else if (status?.state == ModelDownloadState.INSTALLED) {
                        if (entry.format.equals("ONNX", ignoreCase = true) &&
                            entry.runtime == "onnxruntime"
                        ) {
                            OutlinedButton(
                                enabled = !onnxInspecting,
                                onClick = {
                                    scope.launch {
                                        onnxInspecting = true
                                        onnxInspectionMessage = "Opening ONNX graph on local CPU…"
                                        try {
                                            onnxInspectionMessage = withContext(Dispatchers.IO) {
                                                val file = manager.installedFile(entry.pack)
                                                    ?: error("Verified ONNX model file is no longer available.")
                                                NorthstarOnnxRuntime.inspectModel(file.absolutePath, device.cpuCores)
                                            }
                                        } catch (error: Exception) {
                                            onnxInspectionMessage = error.message ?: "ONNX model inspection failed."
                                        } finally {
                                            onnxInspecting = false
                                        }
                                    }
                                }
                            ) { Text(if (onnxInspecting) "Inspecting…" else "Inspect ONNX model") }
                        }
                        if (entry.family == "language-planner" &&
                            entry.format.equals("GGUF", ignoreCase = true) &&
                            entry.runtime == "llama.cpp"
                        ) {
                            Button(
                                enabled = !inferenceRunning && inferencePrompt.isNotBlank() && NorthstarLlamaRuntime.isAvailable,
                                onClick = {
                                    scope.launch {
                                        inferenceRunning = true
                                        inferenceMessage = "Loading local model and running an offline test…"
                                        try {
                                            val result = withContext(Dispatchers.IO) {
                                                val file = manager.installedFile(entry.pack)
                                                    ?: error("Verified model file is no longer available.")
                                                val handle = NorthstarLlamaRuntime.loadModel(
                                                    file.absolutePath, 1024, device.cpuCores.coerceIn(1, 4)
                                                )
                                                try {
                                                    NorthstarLlamaRuntime.generateChatMl(
                                                        handle,
                                                        inferencePrompt.trim(),
                                                        160
                                                    )
                                                } finally {
                                                    NorthstarLlamaRuntime.closeModel(handle)
                                                }
                                            }
                                            inferenceMessage = if (result.isBlank()) {
                                                "The model ran but returned no visible text."
                                            } else {
                                                "Offline model response: $result"
                                            }
                                        } catch (error: Exception) {
                                            inferenceMessage = error.message ?: "Local inference failed."
                                        } finally {
                                            inferenceRunning = false
                                        }
                                    }
                                }
                            ) { Text(if (inferenceRunning) "Generating…" else "Run prompt offline") }
                        }
                        OutlinedButton(
                            onClick = {
                                scope.launch {
                                    withContext(Dispatchers.IO) { manager.remove(entry.pack) }
                                    statuses[entry.pack.id] = ModelDownloadStatus(entry.pack.id, null, ModelDownloadState.MISSING)
                                }
                            }
                        ) { Text("Remove model") }
                    } else {
                        Button(
                            onClick = {
                                scope.launch {
                                    try {
                                        message = downloadAndVerifyPack(entry, manager) { statuses[entry.pack.id] = it }
                                    } catch (error: Exception) {
                                        message = error.message ?: "Model download failed."
                                    }
                                }
                            },
                            enabled = deviceCompatible &&
                                status?.state != ModelDownloadState.RUNNING &&
                                status?.state != ModelDownloadState.QUEUED &&
                                status?.state != ModelDownloadState.VERIFYING
                        ) { Text("Download model") }
                    }
                }
            }
        }

        item {
            Spacer(Modifier.height(4.dp))
            Text("${ModelCatalog.families.size} model departments · research candidates", style = MaterialTheme.typography.titleMedium)
            Text("Only signed packs above are installable. Research candidates are not download sources.", style = MaterialTheme.typography.bodySmall)
        }
        items(ModelCatalog.families, key = { "family-${it.id}" }) { family ->
            Card(modifier = Modifier.fillMaxWidth(), shape = RoundedCornerShape(16.dp)) {
                Column(Modifier.padding(14.dp), verticalArrangement = Arrangement.spacedBy(5.dp)) {
                    Row(horizontalArrangement = Arrangement.SpaceBetween) {
                        Text(family.name, style = MaterialTheme.typography.titleMedium, modifier = Modifier.weight(1f))
                        Text(if (family.firstInstall) "Starter candidate" else family.tier, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.primary)
                    }
                    Text(family.purpose, style = MaterialTheme.typography.bodySmall)
                    Text("Candidates: ${family.candidates}", style = MaterialTheme.typography.bodySmall)
                    Text("Compatibility: ${family.tier}", style = MaterialTheme.typography.labelSmall)
                    Text(family.state, style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.secondary)
                    Text("Not installed unless listed above as a verified pack", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
        }
        item { Spacer(Modifier.height(16.dp)) }
    }
}

@Composable
private fun MiniLabScreen() {
    val context = LocalContext.current
    val checkpointFile = remember(context) { java.io.File(context.filesDir, "northstar-minilab-demo.chk") }
    var nativeStatus by remember { mutableStateOf("Checking native Rust runtime…") }
    var trainingResult by remember { mutableStateOf("Run the CPU demo to train a tiny model from scratch on this phone.") }
    var running by remember { mutableStateOf(false) }
    var datasetPath by remember { mutableStateOf<String?>(null) }
    var datasetName by remember { mutableStateOf("No dataset selected") }
    var rightsConfirmed by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()
    val picker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) scope.launch {
            val result = runCatching {
                withContext(Dispatchers.IO) {
                    val file = java.io.File(context.cacheDir, "northstar-import.csv")
                    context.contentResolver.openInputStream(uri)?.use { input ->
                        file.outputStream().use { output ->
                            val buffer = ByteArray(8192)
                            var total = 0L
                            while (true) {
                                val n = input.read(buffer)
                                if (n < 0) break
                                total += n
                                require(total <= 10L * 1024L * 1024L) { "CSV exceeds the 10 MB limit." }
                                output.write(buffer, 0, n)
                            }
                        }
                    } ?: error("Could not open selected file.")
                    require(file.length() > 0) { "Selected CSV is empty." }
                    file
                }
            }
            result.onSuccess {
                datasetPath = it.absolutePath
                datasetName = uri.lastPathSegment?.substringAfterLast('/') ?: "Imported CSV"
                rightsConfirmed = false
                trainingResult = "CSV imported. Confirm usage rights before training."
            }.onFailure {
                datasetPath = null
                datasetName = "Import failed"
                trainingResult = it.message ?: "Dataset import failed."
            }
        }
    }

    LaunchedEffect(Unit) {
        nativeStatus = runCatching { NativeMiniLab.engineInfo() }
            .getOrElse { "Native runtime unavailable: ${it.message ?: "library not packaged"}" }
    }

    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(18.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        Text("Northstar MiniLab", style = MaterialTheme.typography.headlineSmall)
        Card(shape = RoundedCornerShape(16.dp), colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.secondaryContainer)) {
            Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                Text("Native Rust CPU engine", style = MaterialTheme.typography.titleMedium)
                Text(nativeStatus, style = MaterialTheme.typography.bodySmall)
                Button(
                    onClick = { running = true },
                    enabled = !running && nativeStatus.startsWith("Northstar Rust MiniLab")
                ) { Text(if (running) "Training…" else "Run on-device training test") }
                LaunchedEffect(running) {
                    if (running) {
                        trainingResult = withContext(Dispatchers.Default) {
                            runCatching { NativeMiniLab.trainCpuDemo(checkpointFile.absolutePath) }
                                .getOrElse { "Training failed: ${it.message ?: "unknown error"}" }
                        }
                        running = false
                    }
                }
                Text(trainingResult, style = MaterialTheme.typography.bodySmall)
                Text(
                    if (checkpointFile.exists()) "Saved checkpoint: ${checkpointFile.length()} bytes · app-private storage"
                    else "No saved checkpoint yet",
                    style = MaterialTheme.typography.labelSmall
                )
                OutlinedButton(
                    onClick = {
                        if (running) return@OutlinedButton
                        running = true
                        scope.launch {
                            val downloaded = withContext(Dispatchers.IO) {
                                runCatching {
                                    val zipFile = java.io.File(context.cacheDir, "uci-banknote.zip")
                                    val dataFile = java.io.File(context.cacheDir, "uci-banknote.txt")
                                    val connection = java.net.URL("https://archive.ics.uci.edu/static/public/267/banknote+authentication.zip").openConnection()
                                    connection.connectTimeout = 15000
                                    connection.readTimeout = 30000
                                    connection.getInputStream().use { input ->
                                        zipFile.outputStream().use { output ->
                                            val buffer = ByteArray(8192)
                                            var total = 0L
                                            while (true) {
                                                val n = input.read(buffer)
                                                if (n < 0) break
                                                total += n
                                                require(total <= 2L * 1024L * 1024L) { "UCI archive exceeded the 2 MB safety limit." }
                                                output.write(buffer, 0, n)
                                            }
                                        }
                                    }
                                    var found = false
                                    java.util.zip.ZipInputStream(zipFile.inputStream()).use { zip ->
                                        while (true) {
                                            val entry = zip.nextEntry ?: break
                                            if (!entry.isDirectory && entry.name.substringAfterLast('/') == "data_banknote_authentication.txt") {
                                                dataFile.outputStream().use { output ->
                                                    val buffer = ByteArray(8192)
                                                    var total = 0L
                                                    while (true) {
                                                        val n = zip.read(buffer)
                                                        if (n < 0) break
                                                        total += n
                                                        require(total <= 10L * 1024L * 1024L) { "Dataset exceeded the 10 MB limit." }
                                                        output.write(buffer, 0, n)
                                                    }
                                                }
                                                found = true
                                                break
                                            }
                                            zip.closeEntry()
                                        }
                                    }
                                    zipFile.delete()
                                    require(found && dataFile.length() > 0) { "Expected UCI banknote dataset was not found in the archive." }
                                    dataFile
                                }
                            }
                            downloaded.onSuccess {
                                datasetPath = it.absolutePath
                                datasetName = "UCI Banknote Authentication · CC BY 4.0 · 1,372 rows"
                                rightsConfirmed = false
                                trainingResult = "Dataset downloaded from UCI. Attribute the dataset to Volker Lohweg and UCI before redistributing derived dataset material."
                            }.onFailure {
                                trainingResult = it.message ?: "UCI dataset download failed."
                            }
                            running = false
                        }
                    },
                    enabled = !running
                ) { Text(if (running) "Downloading…" else "Download free UCI dataset") }
                Text("UCI Banknote Authentication · 1,372 rows · CC BY 4.0 · attribution required", style = MaterialTheme.typography.labelSmall)
                OutlinedButton(onClick = { picker.launch(arrayOf("text/*", "text/csv", "application/vnd.ms-excel")) }, enabled = !running) {
                    Text("Import another feature CSV")
                }
                Text(datasetName, style = MaterialTheme.typography.bodySmall)
                Row(verticalAlignment = androidx.compose.ui.Alignment.CenterVertically) {
                    Checkbox(checked = rightsConfirmed, onCheckedChange = { rightsConfirmed = it })
                    Text("I own or have permission to use this dataset for training", style = MaterialTheme.typography.bodySmall)
                }
                Button(
                    onClick = {
                        val path = datasetPath ?: return@Button
                        running = true
                        scope.launch {
                            trainingResult = try {
                                withContext(Dispatchers.Default) {
                                    NativeMiniLab.trainCsvDataset(path, checkpointFile.absolutePath)
                                }
                            } finally {
                                withContext(Dispatchers.IO) { java.io.File(path).delete() }
                                datasetPath = null
                                datasetName = "Imported CSV removed after training"
                                rightsConfirmed = false
                                running = false
                            }
                        }
                    },
                    enabled = !running && datasetPath != null && rightsConfirmed && nativeStatus.startsWith("Northstar Rust MiniLab")
                ) { Text(if (running) "Training dataset…" else "Train and evaluate CSV") }
                Text("CSV columns must be x1,x2,label. Binary labels 0/1, at least 12 rows, at least 4 examples per class, maximum 10 MB and 20,000 rows. A deterministic stratified split keeps test data out of training.", style = MaterialTheme.typography.labelSmall)
            }
        }
        Text("Local learning pipeline status", style = MaterialTheme.typography.titleMedium)
        ModuleCard("Feedback journal", "SQLite metadata capture exists; production jobs are not yet wired to it.", "Implemented")
        ModuleCard("Rights and approval gate", "Training eligibility is off by default and requires a human approval plus provenance reference.", "Implemented")
        ModuleCard("Dataset builder", "Feature extraction, approved sample export and train/validation/test splitting.", "Not implemented")
        ModuleCard("Training and evaluation", "The native CPU demo is connected; production dataset pipelines and model registry remain in development.", "Foundation")
        ModuleCard("Model release", "Quantization, compatibility checks, rollback and signed model packages.", "Not implemented")
        Text("The demo trains only on synthetic test data. It does not use generated customer media or silently approve training rights.")
    }
}

@Composable
private fun DeviceProfileCard(device: DeviceProfile) {
    Card(modifier = Modifier.fillMaxWidth(), shape = RoundedCornerShape(16.dp)) {
        Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(5.dp)) {
            Text("Device profile · Initial screening", style = MaterialTheme.typography.titleMedium)
            Text("${device.manufacturer} ${device.device}")
            Text("SoC: ${device.soc}")
            Text("Android ${device.androidVersion} · ${device.cpuCores} CPU cores")
            Text("RAM: ${device.totalRamMb / 1024} GB total · ${device.availableRamMb / 1024} GB available")
            Text("Free app storage: ${device.freeStorageMb / 1024} GB")
            Text("ABI: ${device.supportedAbis.firstOrNull() ?: "Unknown"}")
            Text(device.tier, color = MaterialTheme.colorScheme.primary)
            Text("Final model compatibility requires per-model runtime and accelerator tests.", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
    }
}

@Composable
private fun ModuleCard(title: String, description: String, action: String, onClick: (() -> Unit)? = null) {
    Card(
        modifier = Modifier.fillMaxWidth().then(if (onClick != null) Modifier.clickable { onClick() } else Modifier),
        shape = RoundedCornerShape(16.dp)
    ) {
        Row(modifier = Modifier.padding(16.dp), horizontalArrangement = Arrangement.SpaceBetween) {
            Column(modifier = Modifier.weight(1f)) {
                Text(title, style = MaterialTheme.typography.titleMedium)
                Spacer(Modifier.height(4.dp))
                Text(description, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            Text(action, style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.primary)
        }
    }
}
