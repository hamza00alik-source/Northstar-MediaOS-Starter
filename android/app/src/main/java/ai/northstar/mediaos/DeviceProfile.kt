package ai.northstar.mediaos

import android.app.ActivityManager
import android.content.Context
import android.os.Build
import android.os.Environment
import android.os.StatFs

data class DeviceProfile(
    val manufacturer: String,
    val device: String,
    val soc: String,
    val androidVersion: String,
    val supportedAbis: List<String>,
    val cpuCores: Int,
    val totalRamMb: Long,
    val availableRamMb: Long,
    val freeStorageMb: Long,
    val tier: String
) {
    companion object {
        fun detect(context: Context): DeviceProfile {
            val activityManager = context.getSystemService(Context.ACTIVITY_SERVICE) as ActivityManager
            val memory = ActivityManager.MemoryInfo().also(activityManager::getMemoryInfo)
            val storage = StatFs(context.filesDir.absolutePath)
            val totalRamMb = memory.totalMem / (1024L * 1024L)
            val availableRamMb = memory.availMem / (1024L * 1024L)
            val freeStorageMb = (storage.availableBytes / (1024L * 1024L))
            val soc = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) Build.SOC_MODEL else Build.HARDWARE
            val tier = when {
                totalRamMb >= 12_000 && freeStorageMb >= 20_000 -> "Tier C · flagship candidate"
                totalRamMb >= 6_000 && freeStorageMb >= 8_000 -> "Tier B · capable device"
                else -> "Tier A · broad Android baseline"
            }
            return DeviceProfile(
                manufacturer = Build.MANUFACTURER.orEmpty(),
                device = Build.MODEL.orEmpty(),
                soc = soc.orEmpty(),
                androidVersion = Build.VERSION.RELEASE.orEmpty(),
                supportedAbis = Build.SUPPORTED_ABIS.toList(),
                cpuCores = Runtime.getRuntime().availableProcessors(),
                totalRamMb = totalRamMb,
                availableRamMb = availableRamMb,
                freeStorageMb = freeStorageMb,
                tier = tier
            )
        }
    }
}
