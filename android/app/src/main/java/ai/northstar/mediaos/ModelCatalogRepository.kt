package ai.northstar.mediaos

import java.io.ByteArrayOutputStream
import java.net.URL
import javax.net.ssl.HttpsURLConnection

object ModelCatalogRepository {
    private const val MAX_MANIFEST_BYTES = 1_048_576

    /**
     * Fetches and verifies a signed catalogue. Call from Dispatchers.IO.
     * Redirects are disabled so the configured HTTPS endpoint is not silently
     * redirected to a different host or to an insecure transport.
     */
    fun fetchVerified(): List<VerifiedModelPack> {
        val endpoint = BuildConfig.MODEL_CATALOG_URL.trim()
        require(endpoint.isNotEmpty()) { "No model catalogue endpoint is configured in this build." }
        val parsed = URL(endpoint)
        require(parsed.protocol.equals("https", ignoreCase = true) && parsed.host.isNotBlank()) {
            "The model catalogue endpoint must use HTTPS."
        }

        val connection = parsed.openConnection() as? HttpsURLConnection
            ?: throw IllegalArgumentException("The model catalogue endpoint is not HTTPS.")
        connection.connectTimeout = 15_000
        connection.readTimeout = 20_000
        connection.instanceFollowRedirects = false
        connection.requestMethod = "GET"
        connection.setRequestProperty("Accept", "application/json")

        try {
            connection.connect()
            require(connection.responseCode == HttpsURLConnection.HTTP_OK) {
                "Model catalogue request failed with HTTP ${connection.responseCode}."
            }
            val declaredLength = connection.contentLengthLong
            require(declaredLength <= MAX_MANIFEST_BYTES || declaredLength < 0L) {
                "Model catalogue exceeds the 1 MiB size limit."
            }

            val bytes = ByteArrayOutputStream()
            connection.inputStream.use { input ->
                val buffer = ByteArray(8192)
                while (true) {
                    val count = input.read(buffer)
                    if (count < 0) break
                    require(bytes.size() + count <= MAX_MANIFEST_BYTES) {
                        "Model catalogue exceeds the 1 MiB size limit."
                    }
                    bytes.write(buffer, 0, count)
                }
            }
            return ModelManifestVerifier.verify(bytes.toString(Charsets.UTF_8.name()))
        } finally {
            connection.disconnect()
        }
    }
}
