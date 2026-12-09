package ai.northstar.mediaos

import java.io.Closeable
import java.io.File
import java.io.RandomAccessFile
import java.util.concurrent.CompletableFuture
import java.util.concurrent.Executors
import java.util.concurrent.ScheduledExecutorService
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean

/**
 * Runs a continuous, locally generated spoken programme.
 *
 * This director deliberately does not fetch live facts or ingest platform chat.
 * It produces an editorial sequence from the user-supplied topic and persona,
 * generates each segment with the on-device language model, synthesizes speech
 * with Kokoro, then waits for playback duration before producing the next segment.
 */
class AutonomousShowDirector(
    private val textRuntime: LocalTextRuntime,
    private val voiceRuntime: KokoroTtsRuntime,
    private val voiceModel: LocalModel,
    private val speakerId: Int,
    private val outputDirectory: File,
    private val onSegmentReady: (segmentNumber: Long, title: String, script: String, audio: File) -> Unit,
    private val onError: (message: String) -> Unit,
) : Closeable {
    private val running = AtomicBoolean(false)
    private val scheduler: ScheduledExecutorService = Executors.newSingleThreadScheduledExecutor()
    private var persona: String = ""
    private var topic: String = ""
    private var segmentNumber = 0L

    @Synchronized
    fun start(hostPersona: String, showTopic: String) {
        require(hostPersona.isNotBlank()) { "Host personality is required" }
        require(showTopic.isNotBlank()) { "Show topic is required" }
        check(running.compareAndSet(false, true)) { "The autonomous show is already running" }
        persona = hostPersona.trim()
        topic = showTopic.trim()
        segmentNumber = 0L
        scheduleNext(0L)
    }

    fun isRunning(): Boolean = running.get()

    fun stop() {
        running.set(false)
    }

    private fun scheduleNext(delayMs: Long) {
        if (!running.get()) return
        scheduler.schedule({ generateNextSegment() }, delayMs, TimeUnit.MILLISECONDS)
    }

    private fun generateNextSegment() {
        if (!running.get()) return
        val number = ++segmentNumber
        val title = ShowProgrammeProtocol.segmentTitle(number)
        val prompt = ShowProgrammeProtocol.buildPrompt(persona, topic, number)
        textRuntime.generate(prompt).whenComplete textResult@ { generated, textError ->
            if (!running.get()) return@textResult
            if (textError != null) {
                fail("Host script generation failed: ${textError.cause?.message ?: textError.message}")
                return@whenComplete
            }
            val script = generated.trim()
            if (script.isBlank()) {
                fail("The local language model returned an empty show segment.")
                return@whenComplete
            }
            val audioFile = File(outputDirectory, "show-segment-${number}-${System.currentTimeMillis()}.wav")
            voiceRuntime.generate(voiceModel, script, speakerId, audioFile).whenComplete voiceResult@ { audio, voiceError ->
                if (!running.get()) return@whenComplete
                if (voiceError != null) {
                    fail("Host voice generation failed: ${voiceError.cause?.message ?: voiceError.message}")
                    return@whenComplete
                }
                val durationMs = ShowProgrammeProtocol.wavDurationMs(audio)
                onSegmentReady(number, title, script, audio)
                // Give the player a small transition gap; don't overlap generated segments.
                scheduleNext((durationMs + 2_500L).coerceAtLeast(5_000L))
            }
        }
    }

    private fun fail(message: String) {
        if (running.compareAndSet(true, false)) onError(message)
    }

    override fun close() {
        stop()
        scheduler.shutdownNow()
    }
}

internal object ShowProgrammeProtocol {
    private val segmentTitles = listOf(
        "Opening and welcome",
        "The big picture",
        "A closer look",
        "Practical examples",
        "Audience question",
        "Key takeaways",
        "Next chapter"
    )

    fun segmentTitle(number: Long): String {
        require(number > 0L) { "Segment number must be positive" }
        return segmentTitles[((number - 1L) % segmentTitles.size).toInt()]
    }

    fun buildPrompt(persona: String, topic: String, number: Long): String {
        require(persona.isNotBlank() && topic.isNotBlank() && number > 0L)
        val title = segmentTitle(number)
        return """
            You are the continuous on-camera presenter for a Northstar AI programme.
            Host personality: $persona
            Programme topic: $topic
            Segment number: $number
            Segment role: $title

            Write the next original spoken segment, about 90 to 140 words.
            Make it flow naturally from an ongoing programme without pretending to know
            what earlier segments said. Use clear spoken language, a strong transition,
            and one useful question or thought for viewers. Rotate examples and explanations
            rather than repeating the opening. Do not invent current events, statistics,
            citations, product specifications, or viewer comments. If the topic requires
            current facts that were not supplied, say what should be verified instead.
            Output only the spoken dialogue, without headings or stage directions.
        """.trimIndent()
    }

    fun wavDurationMs(file: File): Long {
        require(file.isFile && file.length() >= 44L) { "WAV file is missing or too short" }
        RandomAccessFile(file, "r").use { wav ->
            val riff = ByteArray(4)
            wav.readFully(riff)
            require(String(riff, Charsets.US_ASCII) == "RIFF") { "Not a RIFF WAV file" }
            wav.seek(28L)
            val byteRate = readLittleEndianInt(wav)
            wav.seek(40L)
            val dataBytes = readLittleEndianInt(wav)
            require(byteRate > 0 && dataBytes >= 0) { "Invalid WAV duration fields" }
            return dataBytes.toLong() * 1_000L / byteRate.toLong()
        }
    }

    private fun readLittleEndianInt(file: RandomAccessFile): Int {
        val b0 = file.read()
        val b1 = file.read()
        val b2 = file.read()
        val b3 = file.read()
        require(minOf(b0, b1, b2, b3) >= 0) { "Truncated WAV header" }
        return (b0 and 0xff) or ((b1 and 0xff) shl 8) or
            ((b2 and 0xff) shl 16) or ((b3 and 0xff) shl 24)
    }
}
