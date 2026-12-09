package ai.northstar.mediaos

import java.net.URI
import java.nio.ByteBuffer
import java.nio.ByteOrder

/**
 * Pure protocol helpers shared by the Android streamer and JVM unit tests.
 */
internal object StreamerProtocol {
    fun isValidEndpoint(value: String): Boolean {
        if (value.isBlank() || value.any { it.isWhitespace() }) return false
        return runCatching {
            val uri = URI(value.trim())
            (uri.scheme.equals("rtmp", ignoreCase = true) ||
                uri.scheme.equals("rtmps", ignoreCase = true)) &&
                !uri.host.isNullOrBlank() &&
                !uri.rawPath.isNullOrBlank()
        }.getOrDefault(false)
    }

    fun shouldScheduleReconnect(sessionActive: Boolean, retryPending: Boolean, attempts: Int, maxAttempts: Int): Boolean {
        return sessionActive && !retryPending && attempts < maxAttempts
    }

    fun reconnectDelayMs(attemptIndex: Int): Long {
        require(attemptIndex >= 0) { "Reconnect attempt cannot be negative" }
        return (2_000L shl attemptIndex.coerceAtMost(4)).coerceAtMost(30_000L)
    }

    fun silentWavHeader(sampleRate: Int, sampleCount: Int): ByteArray {
        require(sampleRate > 0) { "Sample rate must be positive" }
        require(sampleCount > 0) { "Sample count must be positive" }
        val dataBytes = Math.multiplyExact(sampleCount, 2)
        val header = ByteBuffer.allocate(44).order(ByteOrder.LITTLE_ENDIAN)
        header.put("RIFF".toByteArray(Charsets.US_ASCII))
        header.putInt(36 + dataBytes)
        header.put("WAVE".toByteArray(Charsets.US_ASCII))
        header.put("fmt ".toByteArray(Charsets.US_ASCII))
        header.putInt(16)
        header.putShort(1)
        header.putShort(1)
        header.putInt(sampleRate)
        header.putInt(sampleRate * 2)
        header.putShort(2)
        header.putShort(16)
        header.put("data".toByteArray(Charsets.US_ASCII))
        header.putInt(dataBytes)
        return header.array()
    }
}
