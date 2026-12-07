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
        if (endpoint.isEmpty()) return builtInStarterPacks()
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
    /**
     * Source-pinned starter packs. Every model file is SHA-256 verified after
     * download. Exact byte counts are not embedded where the upstream file
     * browser only publishes rounded sizes; checksum verification is mandatory.
     */
    private fun builtInStarterPacks(): List<VerifiedModelPack> {
        val qwen = ModelPack(
            id = "qwen3-0.6b-q3km",
            version = "81496c52a327f2d003b5d6384b69a35cc59d4c01",
            fileName = "Qwen3-0.6B.Q3_K_M.gguf",
            downloadUrl = "https://huggingface.co/QuantFactory/Qwen3-0.6B-GGUF/resolve/81496c52a327f2d003b5d6384b69a35cc59d4c01/Qwen3-0.6B.Q3_K_M.gguf",
            expectedSha256 = "8e2f3ff6f718dbc76616a2f509341675262b8a864996bca6877a4557bdb5c88a",
            expectedBytes = -1L,
            minimumFreeBytes = 700L * 1024L * 1024L
        )
        val smol = ModelPack(
            id = "smollm2-360m-instruct-q4km",
            version = "ab928a97ee49f3a015f35194879f68211291d6ca",
            fileName = "SmolLM2-360M-Instruct-Q4_K_M.gguf",
            downloadUrl = "https://huggingface.co/bartowski/SmolLM2-360M-Instruct-GGUF/resolve/ab928a97ee49f3a015f35194879f68211291d6ca/SmolLM2-360M-Instruct-Q4_K_M.gguf",
            expectedSha256 = "2fa3f013dcdd7b99f9b237717fa0b12d75bbb89984cc1274be1471a465bac9c2",
            expectedBytes = -1L,
            minimumFreeBytes = 450L * 1024L * 1024L
        )
        return listOf(
            VerifiedModelPack(
                pack = qwen,
                licenseId = "Apache-2.0",
                licenseUrl = "https://huggingface.co/Qwen/Qwen3-0.6B-GGUF",
                minimumAndroidApi = 26,
                supportedAbis = setOf("arm64-v8a", "armeabi-v7a", "x86_64"),
                family = "language-planner",
                autoInstallOnFirstLaunch = true,
                minimumRamMb = 1400L,
                recommendedRamMb = 2200L,
                minimumFreeStorageMb = 700L,
                runtime = "llama.cpp",
                format = "GGUF",
                modality = "text-generation"
            ),
            VerifiedModelPack(
                pack = smol,
                licenseId = "Apache-2.0",
                licenseUrl = "https://huggingface.co/HuggingFaceTB/SmolLM2-360M-Instruct",
                minimumAndroidApi = 26,
                supportedAbis = setOf("arm64-v8a", "armeabi-v7a", "x86_64"),
                family = "language-planner",
                autoInstallOnFirstLaunch = false,
                minimumRamMb = 1100L,
                recommendedRamMb = 1600L,
                minimumFreeStorageMb = 450L,
                runtime = "llama.cpp",
                format = "GGUF",
                modality = "text-generation"
            )
        )
    }

}
