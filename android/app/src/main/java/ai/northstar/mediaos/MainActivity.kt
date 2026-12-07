package ai.northstar.mediaos

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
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
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.Button
import androidx.compose.material3.OutlinedButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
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
    MaterialTheme {
        Surface(modifier = Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {
            LazyColumn(
                modifier = Modifier.fillMaxSize(),
                contentPadding = PaddingValues(20.dp),
                verticalArrangement = Arrangement.spacedBy(14.dp)
            ) {
                item {
                    Text("NORTHSTAR", style = MaterialTheme.typography.labelLarge, color = MaterialTheme.colorScheme.primary)
                    Text("MediaOS", style = MaterialTheme.typography.headlineLarge)
                    Text("Your local-first AI media company", style = MaterialTheme.typography.bodyMedium)
                }
                item {
                    Card(shape = RoundedCornerShape(20.dp), colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.primaryContainer)) {
                        Column(Modifier.padding(18.dp)) {
                            Text("Studio workspace", style = MaterialTheme.typography.titleLarge)
                            Spacer(Modifier.height(6.dp))
                            Text("Plan campaigns, create multi-shot stories, produce media and prepare platform-ready exports.")
                            Spacer(Modifier.height(12.dp))
                            Button(onClick = { }) { Text("Open Studio") }
                        }
                    }
                }
                item {
                    Text("Company modules", style = MaterialTheme.typography.titleMedium)
                    Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                        ModuleCard("Research Desk", "Live trends, sources, competitor research and fact checks", "Research")
                        ModuleCard("Creative Studio", "Briefs, scripts, storyboards, images, video and audio", "Create")
                        ModuleCard("Publishing", "Platform connections, schedules, captions and upload status", "Connect")
                        ModuleCard("Analytics", "Campaign results, performance and recommendations", "Analyse")
                        ModuleCard("Model Center", "Compatible models, downloads, storage and runtime status", "Manage models")
                        ModuleCard("MiniLab", "Approved data, local training, evaluation and model versions", "Open MiniLab")
                    }
                }
                item {
                    Text("Device-first AI", style = MaterialTheme.typography.titleMedium)
                    Text("Models run on this device. Internet is used for research, model downloads and platform connections—not cloud inference.", style = MaterialTheme.typography.bodyMedium)
                }
                item {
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
            }
        }
    }
}

@Composable
private fun ModuleCard(title: String, description: String, action: String) {
    Card(modifier = Modifier.fillMaxWidth(), shape = RoundedCornerShape(16.dp)) {
        Row(modifier = Modifier.padding(16.dp), horizontalArrangement = Arrangement.SpaceBetween) {
            Column(modifier = Modifier.weight(1f)) {
                Text(title, style = MaterialTheme.typography.titleMedium)
                Spacer(Modifier.height(4.dp))
                Text(description, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            OutlinedButton(onClick = { }) { Text(action) }
        }
    }
}
