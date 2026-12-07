package ai.northstar.mediaos

import android.os.Bundle
import androidx.activity.ComponentActivity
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
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp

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
                        listOf("Home", "Models", "MiniLab").forEach { screen ->
                            if (activeScreen == screen) {
                                Button(onClick = { activeScreen = screen }) { Text(screen) }
                            } else {
                                OutlinedButton(onClick = { activeScreen = screen }) { Text(screen) }
                            }
                        }
                    }
                }
                when (activeScreen) {
                    "Models" -> ModelCenterScreen(device)
                    "MiniLab" -> MiniLabScreen()
                    else -> HomeScreen(device, onOpenModels = { activeScreen = "Models" }, onOpenMiniLab = { activeScreen = "MiniLab" })
                }
            }
        }
    }
}

@Composable
private fun HomeScreen(
    device: DeviceProfile,
    onOpenModels: () -> Unit,
    onOpenMiniLab: () -> Unit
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
        ModuleCard("Creative Studio", "Briefs, scripts, storyboards, images, video and audio", "Foundation")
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

@Composable
private fun ModelCenterScreen(device: DeviceProfile) {
    LazyColumn(
        modifier = Modifier.fillMaxSize(),
        contentPadding = PaddingValues(horizontal = 18.dp, vertical = 4.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        item {
            Text("Model Center", style = MaterialTheme.typography.headlineSmall)
            Text("Device profile: ${device.tier}", style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.primary)
            Spacer(Modifier.height(4.dp))
            Card(shape = RoundedCornerShape(16.dp), colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.secondaryContainer)) {
                Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Text("No verified model packs are available yet.", style = MaterialTheme.typography.titleMedium)
                    Text("This build does not contain model weights. Downloads will appear only after a signed catalogue provides a verified HTTPS source, exact file size, SHA-256 digest and licence record.")
                    Text("Automatic installation is intentionally paused rather than downloading an unverified file.", style = MaterialTheme.typography.bodySmall)
                }
            }
            Spacer(Modifier.height(8.dp))
            Text("10 specialist model families", style = MaterialTheme.typography.titleMedium)
        }
        items(ModelCatalog.families, key = { it.id }) { family ->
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
                    Text("Not installed · download unavailable until verified", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
        }
        item { Spacer(Modifier.height(16.dp)) }
    }
}

@Composable
private fun MiniLabScreen() {
    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(18.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        Text("Northstar MiniLab", style = MaterialTheme.typography.headlineSmall)
        Text("Local learning pipeline status", style = MaterialTheme.typography.titleMedium)
        ModuleCard("Feedback journal", "SQLite metadata capture exists; production jobs are not yet wired to it.", "Implemented")
        ModuleCard("Rights and approval gate", "Training eligibility is off by default and requires a human approval plus provenance reference.", "Implemented")
        ModuleCard("Dataset builder", "Feature extraction, approved sample export and train/validation/test splitting.", "Not implemented")
        ModuleCard("Training and evaluation", "On-device training scheduler, holdout evaluation and model registry.", "Not implemented")
        ModuleCard("Model release", "Quantization, compatibility checks, rollback and signed model packages.", "Not implemented")
        Text("The app does not silently train on every generated file. Only explicitly approved, rights-cleared feedback can enter a future training dataset.")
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
