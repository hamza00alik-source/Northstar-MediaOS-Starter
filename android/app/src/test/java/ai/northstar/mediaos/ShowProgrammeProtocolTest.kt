package ai.northstar.mediaos

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.io.FileOutputStream

class ShowProgrammeProtocolTest {
    @Test
    fun programmeRotatesSegmentRoles() {
        assertEquals("Opening and welcome", ShowProgrammeProtocol.segmentTitle(1))
        assertEquals("The big picture", ShowProgrammeProtocol.segmentTitle(2))
        assertEquals("Next chapter", ShowProgrammeProtocol.segmentTitle(7))
        assertEquals("Opening and welcome", ShowProgrammeProtocol.segmentTitle(8))
    }

    @Test
    fun promptIncludesHostTopicAndSegmentRole() {
        val prompt = ShowProgrammeProtocol.buildPrompt("Warm and curious", "Pakistan textile exports", 3)
        assertTrue(prompt.contains("Warm and curious"))
        assertTrue(prompt.contains("Pakistan textile exports"))
        assertTrue(prompt.contains("A closer look"))
        assertTrue(prompt.contains("Do not invent current events"))
    }

    @Test
    fun readsDurationFromPcmWavHeader() {
        val file = File.createTempFile("northstar-show-", ".wav")
        try {
            val sampleRate = 24_000
            val sampleCount = 24_000
            FileOutputStream(file).use { out ->
                out.write(StreamerProtocol.silentWavHeader(sampleRate, sampleCount))
                out.write(ByteArray(sampleCount * 2))
            }
            assertEquals(1_000L, ShowProgrammeProtocol.wavDurationMs(file))
        } finally {
            file.delete()
        }
    }
}
