package ai.northstar.mediaos

import android.content.Context
import java.io.File
import java.util.concurrent.CompletableFuture
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicBoolean

class WanVideoRuntime(context: Context) : AutoCloseable {
    private val app = context.applicationContext
    private val executor: ExecutorService = Executors.newSingleThreadExecutor()
    @Volatile private var process: Process? = null
    private val cancelled = AtomicBoolean(false)

    fun generate(
        packDirectory: File,
        prompt: String,
        onLog: (String) -> Unit,
    ): CompletableFuture<File> = CompletableFuture.supplyAsync({
        require(prompt.isNotBlank()) { "Enter a video prompt first" }
        require(prompt.length <= 2000) { "Video prompt is limited to 2,000 characters" }
        require(!executor.isShutdown) { "Wan runtime is closed" }
        cancelled.set(false)

        val diffusion = File(packDirectory, "Wan2.1-T2V-1.3B-Q4_K_S.gguf")
        val textEncoder = File(packDirectory, "umt5-xxl-encoder-Q4_K_M.gguf")
        val vae = File(packDirectory, "wan_2.1_vae.safetensors")
        require(diffusion.isFile && textEncoder.isFile && vae.isFile) { "Wan model pack is incomplete" }

        val binary = File(app.applicationInfo.nativeLibraryDir, "libquartz-wan.so")
        require(binary.isFile && binary.canExecute()) {
            "Wan native runtime is missing or cannot execute in this APK. Install the Northstar build with the WAN engine."
        }
        val probe = ProcessBuilder(binary.absolutePath, "--list-devices")
            .redirectErrorStream(true)
            .start()
        val deviceList = probe.inputStream.bufferedReader().use { it.readText() }
        require(probe.waitFor() == 0 && deviceList.contains("vulkan", ignoreCase = true)) {
            "This phone does not expose a usable Vulkan backend to Wan. CPU-only Wan generation is not enabled in this mobile profile."
        }
        val outputDirectory = File(app.filesDir, "outputs/wan").apply { mkdirs() }
        val output = File(outputDirectory, "northstar-wan-${System.currentTimeMillis()}.webm")
        val threads = Runtime.getRuntime().availableProcessors().coerceIn(2, 6)
        val command = listOf(
            binary.absolutePath,
            "-M", "vid_gen",
            "--diffusion-model", diffusion.absolutePath,
            "--vae", vae.absolutePath,
            "--t5xxl", textEncoder.absolutePath,
            "-p", prompt,
            "--negative-prompt",
            "low quality, blurry, flicker, distorted anatomy, duplicate limbs, malformed hands, text, subtitles, watermark, static frame",
            "--cfg-scale", "6.0",
            "--sampling-method", "euler",
            "--steps", "8",
            "-W", "416",
            "-H", "240",
            "--video-frames", "17",
            "--fps", "8",
            "--flow-shift", "8.0",
            "--seed", (System.nanoTime() and 0x7fffffff).toString(),
            "--threads", threads.toString(),
            "--diffusion-fa",
            "--backend", "te=cpu,vae=cpu,diffusion=vulkan0",
            "--params-backend", "disk",
            "--max-vram", "cpu=0.20,vulkan0=0.75",
            "--vae-tiling",
            "--output", output.absolutePath
        )
        val log = File(outputDirectory, output.nameWithoutExtension + ".log")
        onLog("Starting Wan2.1 locally · Vulkan diffusion · CPU text encoder and VAE")
        val child = ProcessBuilder(command)
            .directory(outputDirectory)
            .redirectErrorStream(true)
            .redirectOutput(log)
            .start()
        process = child
        try {
            val exitCode = child.waitFor()
            process = null
            if (cancelled.get()) {
                output.delete()
                error("Wan2.1 generation cancelled")
            }
            if (exitCode != 0) {
                val tail = log.takeIf { it.isFile }?.readLines()?.takeLast(18)?.joinToString("\n").orEmpty()
                error("Wan2.1 engine exited with code $exitCode. $tail")
            }
            require(output.isFile && output.length() > 0L) {
                "Wan2.1 finished without producing a video file. Check device Vulkan support and engine log."
            }
            onLog("Wan2.1 generated a local video · ${output.length() / (1024 * 1024)} MB")
            output
        } catch (failure: Throwable) {
            if (child.isAlive) child.destroyForcibly()
            process = null
            output.delete()
            throw failure
        }
    }, executor)

    fun cancel(): Boolean {
        cancelled.set(true)
        val active = process ?: return false
        active.destroy()
        if (active.isAlive) active.destroyForcibly()
        return true
    }

    override fun close() {
        cancel()
        executor.shutdownNow()
    }
}
