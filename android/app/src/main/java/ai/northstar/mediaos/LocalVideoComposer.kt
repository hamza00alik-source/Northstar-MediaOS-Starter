package ai.northstar.mediaos

import android.content.Context
import android.net.Uri
import androidx.media3.common.MediaItem
import androidx.media3.common.MimeTypes
import androidx.media3.common.util.UnstableApi
import androidx.media3.transformer.Composition
import androidx.media3.transformer.EditedMediaItem
import androidx.media3.transformer.EditedMediaItemSequence
import androidx.media3.transformer.ExportResult
import androidx.media3.transformer.ExportException
import androidx.media3.transformer.Transformer
import java.io.File
import java.security.MessageDigest
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.CompletableFuture

/**
 * Offline Android hardware-codec timeline assembly.
 *
 * This edits imported footage/stills into a real MP4. It is not neural video
 * generation; the output receipt must distinguish editing from model inference.
 */
@OptIn(UnstableApi::class)
class LocalVideoComposer(private val context: Context) {
    fun exportProject(
        assets: List<LocalMediaAsset>,
        output: File,
        stillDurationMs: Long = 4_000L,
    ): CompletableFuture<File> {
        val future = CompletableFuture<File>()
        val visualAssets = assets.filter { it.mediaType == "image" || it.mediaType == "video" }
        val audioAsset = assets.firstOrNull { it.mediaType == "audio" }
        require(visualAssets.isNotEmpty()) { "Import at least one image or video before exporting" }
        require(visualAssets.size <= 50) { "Export is limited to 50 visual assets per first-pass timeline" }
        require(stillDurationMs in 1_000L..30_000L) { "Still duration must be 1–30 seconds" }
        require(!output.exists()) { "Output already exists" }

        val hasBackgroundAudio = audioAsset != null
        val editedVisuals = visualAssets.map { asset ->
            val file = File(asset.path)
            require(file.isFile) { "Project asset is missing: ${asset.fileName}" }
            val uri = Uri.fromFile(file)
            val item = if (asset.mediaType == "image") {
                MediaItem.Builder().setUri(uri).setImageDurationMs(stillDurationMs).build()
            } else {
                MediaItem.fromUri(uri)
            }
            EditedMediaItem.Builder(item)
                .setRemoveAudio(hasBackgroundAudio && asset.mediaType == "video")
                .build()
        }

        val visualSequence = if (hasBackgroundAudio) {
            EditedMediaItemSequence.withVideoFrom(editedVisuals)
        } else {
            EditedMediaItemSequence.withAudioAndVideoFrom(editedVisuals)
        }
        val composition = if (audioAsset != null) {
            val audioFile = File(audioAsset.path)
            require(audioFile.isFile) { "Background audio asset is missing" }
            val audioItem = EditedMediaItem.Builder(MediaItem.fromUri(Uri.fromFile(audioFile))).build()
            val audioSequence = EditedMediaItemSequence.withAudioFrom(listOf(audioItem))
                .buildUpon()
                .setIsLooping(true)
                .build()
            Composition.Builder(visualSequence, audioSequence).build()
        } else {
            Composition.Builder(visualSequence).build()
        }

        output.parentFile?.mkdirs()
        val listener = object : Transformer.Listener {
            override fun onCompleted(composition: Composition, exportResult: ExportResult) {
                if (output.isFile && output.length() > 0L) {
                    runCatching { writeExportReceipt(output, assets, stillDurationMs) }
                        .onSuccess { future.complete(output) }
                        .onFailure { future.completeExceptionally(it) }
                } else {
                    future.completeExceptionally(IllegalStateException("Media3 completed without a valid MP4 output"))
                }
            }

            override fun onError(
                composition: Composition,
                exportResult: ExportResult,
                exportException: ExportException,
            ) {
                output.delete()
                File(output.parentFile, output.name + ".receipt.json").delete()
                future.completeExceptionally(exportException)
            }
        }
        try {
            val transformer = Transformer.Builder(context)
                .setVideoMimeType(MimeTypes.VIDEO_H264)
                .setAudioMimeType(MimeTypes.AUDIO_AAC)
                .addListener(listener)
                .build()
            transformer.start(composition, output.absolutePath)
        } catch (failure: Throwable) {
            output.delete()
            File(output.parentFile, output.name + ".receipt.json").delete()
            future.completeExceptionally(failure)
        }
        return future
    }

    private fun writeExportReceipt(output: File, assets: List<LocalMediaAsset>, stillDurationMs: Long) {
        val digest = MessageDigest.getInstance("SHA-256")
        output.inputStream().buffered().use { input ->
            val buffer = ByteArray(1024 * 1024)
            while (true) {
                val count = input.read(buffer)
                if (count < 0) break
                digest.update(buffer, 0, count)
            }
        }
        val inputArray = JSONArray()
        assets.filter { it.mediaType in setOf("image", "video", "audio") }.forEach { asset ->
            inputArray.put(JSONObject().apply {
                put("asset_id", asset.id)
                put("media_type", asset.mediaType)
                put("file_name", asset.fileName)
                put("input_sha256", asset.sha256)
            })
        }
        val receipt = JSONObject().apply {
            put("schema_version", 1)
            put("engine", "androidx.media3-transformer")
            put("operation", "local_media_assembly")
            put("created_at", System.currentTimeMillis())
            put("output_path", output.absolutePath)
            put("output_bytes", output.length())
            put("output_sha256", digest.digest().joinToString("") { "%02x".format(it) })
            put("still_duration_ms", stillDurationMs)
            put("inputs", inputArray)
            put("ai_generated", false)
            put("remote_execution", false)
        }
        File(output.parentFile, output.name + ".receipt.json").writeText(receipt.toString(2))
    }
}
