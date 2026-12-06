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
                if (output.isFile && output.length() > 0L) future.complete(output)
                else future.completeExceptionally(IllegalStateException("Media3 completed without a valid MP4 output"))
            }

            override fun onError(
                composition: Composition,
                exportResult: ExportResult,
                exportException: ExportException,
            ) {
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
            future.completeExceptionally(failure)
        }
        return future
    }
}
