package ai.northstar.mediaos

import android.app.ActivityManager
import android.content.Context
import android.os.Build
import android.os.Environment
import java.util.Locale

data class DeviceProfile(
    val device: String,
    val androidVersion: String,
    val supportedAbis: List<String>,
    val cpuCores: Int,
    val totalRamMb: Long,
    val availableRamMb: Long,
    val availableStorageGb: Double,
) {
    companion object {
        fun detect(context: Context): DeviceProfile {
            val manager = context.getSystemService(Context.ACTIVITY_SERVICE) as ActivityManager
            val memory = ActivityManager.MemoryInfo().also(manager::getMemoryInfo)
            val usable = Environment.getDataDirectory().usableSpace.toDouble() / (1024.0 * 1024.0 * 1024.0)
            return DeviceProfile(
                device = "${Build.MANUFACTURER} ${Build.MODEL}",
                androidVersion = "Android ${Build.VERSION.RELEASE} (API ${Build.VERSION.SDK_INT})",
                supportedAbis = Build.SUPPORTED_ABIS.toList(),
                cpuCores = Runtime.getRuntime().availableProcessors(),
                totalRamMb = memory.totalMem / (1024 * 1024),
                availableRamMb = memory.availMem / (1024 * 1024),
                availableStorageGb = String.format(Locale.US, "%.1f", usable).toDouble(),
            )
        }
    }
}
