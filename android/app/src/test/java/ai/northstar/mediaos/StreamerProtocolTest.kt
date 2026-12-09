package ai.northstar.mediaos

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.nio.ByteBuffer
import java.nio.ByteOrder

class StreamerProtocolTest {
    @Test
    fun acceptsRtmpAndRtmpsStreamUrls() {
        assertTrue(StreamerProtocol.isValidEndpoint("rtmp://live.example.com/app/stream-key"))
        assertTrue(StreamerProtocol.isValidEndpoint("rtmps://live.example.com:443/app/stream-key"))
    }

    @Test
    fun rejectsIncompleteOrUnsafeStreamUrls() {
        assertFalse(StreamerProtocol.isValidEndpoint(""))
        assertFalse(StreamerProtocol.isValidEndpoint("https://live.example.com/app/key"))
        assertFalse(StreamerProtocol.isValidEndpoint("rtmp:///app/key"))
        assertFalse(StreamerProtocol.isValidEndpoint("rtmp://live.example.com"))
        assertFalse(StreamerProtocol.isValidEndpoint("rtmp://live.example.com/app/key with spaces"))
        assertFalse(StreamerProtocol.isValidEndpoint("rtmp://"))
    }

    @Test
    fun reconnectDelayUsesBoundedBackoff() {
        assertArrayEquals(
            longArrayOf(2_000, 4_000, 8_000, 16_000, 30_000, 30_000),
            LongArray(6) { StreamerProtocol.reconnectDelayMs(it) }
        )
    }

    @Test
    fun reconnectDecisionDoesNotDependOnEncoderStreamingFlag() {
        assertTrue(StreamerProtocol.shouldScheduleReconnect(true, false, 0, 5))
        assertFalse(StreamerProtocol.shouldScheduleReconnect(false, false, 0, 5))
        assertFalse(StreamerProtocol.shouldScheduleReconnect(true, true, 0, 5))
        assertFalse(StreamerProtocol.shouldScheduleReconnect(true, false, 5, 5))
    }

    @Test(expected = IllegalArgumentException::class)
    fun rejectsNegativeReconnectAttempt() {
        StreamerProtocol.reconnectDelayMs(-1)
    }

    @Test
    fun createsValidMonoPcmWavHeader() {
        val header = StreamerProtocol.silentWavHeader(sampleRate = 24_000, sampleCount = 24_000)
        assertEquals(44, header.size)
        assertArrayEquals("RIFF".toByteArray(Charsets.US_ASCII), header.copyOfRange(0, 4))
        assertArrayEquals("WAVE".toByteArray(Charsets.US_ASCII), header.copyOfRange(8, 12))
        assertArrayEquals("fmt ".toByteArray(Charsets.US_ASCII), header.copyOfRange(12, 16))
        assertArrayEquals("data".toByteArray(Charsets.US_ASCII), header.copyOfRange(36, 40))
        val values = ByteBuffer.wrap(header).order(ByteOrder.LITTLE_ENDIAN)
        assertEquals(48_036, values.getInt(4))
        assertEquals(24_000, values.getInt(24))
        assertEquals(48_000, values.getInt(28))
        assertEquals(48_000, values.getInt(40))
        assertEquals(1, values.getShort(22).toInt())
        assertEquals(16, values.getShort(34).toInt())
    }
}
