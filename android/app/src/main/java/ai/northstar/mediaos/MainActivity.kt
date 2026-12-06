package ai.northstar.mediaos

import android.net.Uri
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
import androidx.compose.foundation.layout.weight
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Tab
import androidx.compose.material3.TabRow
import androidx.compose.material3.Text
import androidx.compose.runtime.*
import androidx.compose.runtime.DisposableEffect
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import java.util.Locale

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
    val learningStore = remember { LocalLearningStore(context) }
    var models by remember { mutableStateOf(modelStore.list()) }
    var selectedTab by remember { mutableIntStateOf(0) }
    var status by remember { mutableStateOf("Offline workspace ready") }
    val projectStore = remember { ProjectStore(context) }
    var projects by remember { mutableStateOf(projectStore.list()) }
    var projectTitle by remember { mutableStateOf("") }
    var projectBrand by remember { mutableStateOf("") }
    var projectBrief by remember { mutableStateOf("") }
    var projectAspect by remember { mutableStateOf("16:9") }
    var aiPrompt by remember { mutableStateOf("") }
    var aiOutput by remember { mutableStateOf("") }
    var runtimeStatus by remember { mutableStateOf("No local language model loaded") }
    val textRuntime = remember { LocalTextRuntime(context) }
    DisposableEffect(textRuntime) {
        onDispose { textRuntime.close() }
    }
    val mainHandler = remember { Handler(Looper.getMainLooper()) }
    val device = remember { DeviceProfile.detect(context) }
    val picker = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri: Uri? ->
        if (uri != null) {
            runCatching { modelStore.importModel(uri) }
                .onSuccess { status = "Imported ${it.fileName} · SHA-256 verified"; models = modelStore.list() }
                .onFailure { status = "Import failed: ${it.message}" }
        }
    }

    Scaffold { padding ->
        Column(Modifier.fillMaxSize().padding(padding).padding(18.dp)) {
            Text("NORTHSTAR", style = MaterialTheme.typography.headlineMedium)
            Text("MEDIAOS · MOBILE AI STUDIO", style = MaterialTheme.typography.labelMedium)
            Spacer(Modifier.height(8.dp))
            Text(status, style = MaterialTheme.typography.bodySmall)
            Spacer(Modifier.height(14.dp))
            TabRow(selectedTabIndex = selectedTab) {
                listOf("Studio", "Models", "Learning").forEachIndexed { index, title ->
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
                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        listOf("16:9", "9:16", "1:1", "4:3", "3:4").forEach { ratio ->
                            OutlinedButton(onClick = { projectAspect = ratio }) { Text(if (projectAspect == ratio) "✓ $ratio" else ratio) }
                        }
                    }
                    Button(onClick = {
                        runCatching { projectStore.create(projectTitle, projectBrand, projectBrief, projectAspect) }
                            .onSuccess { projectTitle = ""; projectBrand = ""; projectBrief = ""; projects = projectStore.list(); status = "Project created locally" }
                            .onFailure { status = "Project not created: ${it.message}" }
                    }, enabled = projectTitle.isNotBlank()) { Text("Create production project") }
                    Spacer(Modifier.height(8.dp))
                    Text("Projects", style = MaterialTheme.typography.titleMedium)
                    if (projects.isEmpty()) Text("No projects yet. Create the first media project above.")
                    LazyColumn(modifier = Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        items(projects, key = { it.id }) { project ->
                            MetricCard(project.title, "${project.brand} · ${project.aspectRatio}\n${project.brief}")
                        }
                    }
                    MetricCard("Device", device.device)
                    MetricCard("Compute", "${device.cpuCores} CPU cores · ${device.totalRamMb} MB RAM")
                    MetricCard("Available storage", String.format(Locale.US, "%.1f GB", device.availableStorageGb))
                    MetricCard("Model packages", models.size.toString())
                    MetricCard("Training-ready results", learningStore.eligibleCount().toString())
                    Spacer(Modifier.height(10.dp))
                    Text("Local AI assistant", style = MaterialTheme.typography.titleMedium)
                    Text(runtimeStatus, style = MaterialTheme.typography.bodySmall)
                    OutlinedTextField(
                        value = aiPrompt, onValueChange = { aiPrompt = it },
                        label = { Text("Ask the local model to plan or write") },
                        modifier = Modifier.fillMaxWidth(), minLines = 2
                    )
                    Button(onClick = {
                        runtimeStatus = "Generating locally…"
                        textRuntime.generate(aiPrompt).whenComplete { result, error ->
                            mainHandler.post {
                                if (error != null) runtimeStatus = "Generation failed: ${error.cause?.message ?: error.message}"
                                else { aiOutput = result ?: ""; runtimeStatus = "Completed on this device" }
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
                    Text("Imported files remain in app-private storage. No model is fetched from a server.")
                    Spacer(Modifier.height(8.dp))
                    if (models.isEmpty()) Text("No models installed. Import a compatible local model package.")
                    LazyColumn(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        items(models, key = { it.id }) { model ->
                            Column {
                                MetricCard(model.fileName, "${model.format.uppercase()} · ${model.bytes / (1024 * 1024)} MB · ${model.sha256.take(12)}…")
                                if (model.format == "litertlm") {
                                    Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                                        OutlinedButton(onClick = {
                                            runtimeStatus = "Loading CPU model…"
                                            textRuntime.load(model.path, LocalAccelerator.CPU).whenComplete { result, error ->
                                                mainHandler.post { runtimeStatus = error?.cause?.message ?: result ?: "Model load failed" }
                                            }
                                        }) { Text("Load CPU") }
                                        OutlinedButton(onClick = {
                                            runtimeStatus = "Loading GPU model…"
                                            textRuntime.load(model.path, LocalAccelerator.GPU).whenComplete { result, error ->
                                                mainHandler.post { runtimeStatus = error?.cause?.message ?: result ?: "Model load failed" }
                                            }
                                        }) { Text("Load GPU") }
                                        OutlinedButton(onClick = {
                                            runtimeStatus = "Loading NPU model…"
                                            textRuntime.load(model.path, LocalAccelerator.NPU).whenComplete { result, error ->
                                                mainHandler.post { runtimeStatus = error?.cause?.message ?: result ?: "Model load failed" }
                                            }
                                        }) { Text("Load NPU") }
                                    }
                                }
                            }
                        }
                    }
                }
                else -> {
                    Text("Learning laboratory", style = MaterialTheme.typography.titleLarge)
                    Text("Every local model adapter will record real outputs, model revision, prompt and file hashes here.")
                    Spacer(Modifier.height(8.dp))
                    MetricCard("Captured results", learningStore.recent().size.toString())
                    MetricCard("Rights-cleared, reviewed", learningStore.eligibleCount().toString())
                    Text("Training gate: human rating ≥ 4/5 AND explicit training rights. Unreviewed outputs never enter training.")
                    OutlinedButton(onClick = {
                        val directory = java.io.File(context.filesDir, "training/snapshot")
                        runCatching { learningStore.exportTrainingSnapshot(directory) }
                            .onSuccess {
                                status = "Snapshot: ${it.train} train / ${it.validation} validation / ${it.test} test / ${it.preference} preferences. " +
                                    if (it.ready) "Ready for a category trainer." else "Collect more reviewed examples."
                            }
                            .onFailure { status = "Dataset build failed: ${it.message}" }
                    }) { Text("Build local training snapshot") }
                    Text("A manifest is not a model update. Category-specific trainers consume eligible examples only after minimum data and validation checks pass.")
                }
            }
        }
    }
}

@Composable
private fun MetricCard(title: String, value: String) {
    Card(Modifier.fillMaxWidth().padding(vertical = 3.dp)) {
        Column(Modifier.padding(12.dp)) {
            Text(title, style = MaterialTheme.typography.labelMedium)
            Text(value, style = MaterialTheme.typography.bodyLarge)
        }
    }
}
