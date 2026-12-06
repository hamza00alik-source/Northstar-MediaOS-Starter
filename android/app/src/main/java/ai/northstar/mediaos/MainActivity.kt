package ai.northstar.mediaos

import android.net.Uri
import android.os.Bundle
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
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Tab
import androidx.compose.material3.TabRow
import androidx.compose.material3.Text
import androidx.compose.runtime.*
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
                    Text("Local-first media production shell. Projects, assets and model execution stay on this device.")
                    Spacer(Modifier.height(12.dp))
                    MetricCard("Device", device.device)
                    MetricCard("Compute", "${device.cpuCores} CPU cores · ${device.totalRamMb} MB RAM")
                    MetricCard("Available storage", String.format(Locale.US, "%.1f GB", device.availableStorageGb))
                    MetricCard("Model packages", models.size.toString())
                    MetricCard("Training-ready results", learningStore.eligibleCount().toString())
                    Text("Next engine integrations: language · vision · image · video · speech · audio")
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
                            MetricCard(model.fileName, "${model.format.uppercase()} · ${model.bytes / (1024 * 1024)} MB · ${model.sha256.take(12)}…")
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
