package ai.northstar.mediaos

import android.net.Uri
import android.os.Build
import android.util.Base64
import org.json.JSONObject
import java.nio.charset.StandardCharsets
import java.security.KeyFactory
import java.security.Signature
import java.security.spec.X509EncodedKeySpec

data class VerifiedModelPack(
    val pack: ModelPack,
    val licenseId: String,
    val licenseUrl: String,
    val minimumAndroidApi: Int,
    val supportedAbis: Set<String>,
    val family: String,
    val autoInstallOnFirstLaunch: Boolean,
    val minimumRamMb: Long,
    val recommendedRamMb: Long,
    val minimumFreeStorageMb: Long,
    val runtime: String,
    val format: String,
    val modality: String
)

/**
 * Verifies a detached ECDSA/SHA-256 signature over the exact UTF-8 payload bytes.
 *
 * Envelope format:
 * { "payload": "<base64 JSON bytes>", "signature": "<base64 DER ECDSA signature>" }
 *
 * The public key is pinned at build time. An empty key intentionally disables
 * all manifest acceptance; do not ship a release build with the placeholder.
 */
object ModelManifestVerifier {
    fun verify(envelopeJson: String): List<VerifiedModelPack> {
        val publicKeyBase64 = BuildConfig.MODEL_CATALOG_PUBLIC_KEY_X509_BASE64.trim()
        require(publicKeyBase64.isNotEmpty()) {
            "No trusted model-catalogue public key is pinned in this build."
        }

        val envelope = JSONObject(envelopeJson)
        val payloadBytes = Base64.decode(envelope.getString("payload"), Base64.DEFAULT)
        val signatureBytes = Base64.decode(envelope.getString("signature"), Base64.DEFAULT)

        val publicKeyBytes = Base64.decode(publicKeyBase64, Base64.DEFAULT)
        val publicKey = KeyFactory.getInstance("EC")
            .generatePublic(X509EncodedKeySpec(publicKeyBytes))
        val verifier = Signature.getInstance("SHA256withECDSA")
        verifier.initVerify(publicKey)
        verifier.update(payloadBytes)
        require(verifier.verify(signatureBytes)) {
            "Model catalogue signature is invalid."
        }

        val payload = JSONObject(String(payloadBytes, StandardCharsets.UTF_8))
        require(payload.optInt("schema_version", -1) == 1) {
            "Unsupported model catalogue schema."
        }
        val models = payload.optJSONArray("models")
            ?: throw IllegalArgumentException("Model catalogue has no models array.")
        val seenIds = mutableSetOf<String>()
        var autoInstallCount = 0
        val verified = mutableListOf<VerifiedModelPack>()

        for (index in 0 until models.length()) {
            val item = models.getJSONObject(index)
            val id = item.getString("id")
            require(id.matches(Regex("[a-zA-Z0-9._-]{1,80}"))) { "Invalid model ID: $id" }
            require(seenIds.add(id)) { "Duplicate model ID: $id" }

            val version = item.getString("version").trim()
            val fileName = item.getString("file_name").trim()
            val downloadUrl = item.getString("download_url").trim()
            val sha256 = item.getString("sha256").trim()
            val expectedBytes = item.getLong("bytes")
            val licenseId = item.getString("license_id").trim()
            val licenseUrl = item.getString("license_url").trim()
            val minimumAndroidApi = item.optInt("minimum_android_api", 26)
            val family = item.getString("family").trim()
            val autoInstall = item.optBoolean("auto_install_on_first_launch", false)
            val minimumRamMb = item.optLong("minimum_ram_mb", 0L)
            val recommendedRamMb = item.optLong("recommended_ram_mb", minimumRamMb)
            val minimumFreeStorageMb = item.optLong(
                "minimum_free_storage_mb",
                (expectedBytes / (1024L * 1024L)) + 256L
            )
            val runtime = item.optString("runtime", "unspecified").trim()
            val format = item.optString("format", "unknown").trim()
            val modality = item.optString("modality", family).trim()
            if (autoInstall) {
                require(family == "language-planner") { "Only the language planner may be auto-installed." }
                autoInstallCount += 1
                require(autoInstallCount <= 1) { "Only one starter pack may be auto-installed." }
            }
            val uri = Uri.parse(downloadUrl)
            val licenseUri = Uri.parse(licenseUrl)

            require(version.isNotBlank()) { "Model $id has no version." }
            require(fileName.matches(Regex("[a-zA-Z0-9._-]{1,160}"))) {
                "Model $id has an unsafe filename."
            }
            require(uri.scheme == "https" && !uri.host.isNullOrBlank() &&
                uri.userInfo == null && uri.fragment == null
            ) { "Model $id must use a clean HTTPS download URL." }
            require(sha256.matches(Regex("[a-fA-F0-9]{64}"))) {
                "Model $id has an invalid SHA-256 digest."
            }
            require(expectedBytes > 0L) { "Model $id has an invalid file size." }
            require(minimumRamMb in 0L..131072L) { "Model $id has an invalid minimum RAM requirement." }
            require(recommendedRamMb in minimumRamMb..131072L) { "Model $id has an invalid recommended RAM requirement." }
            require(minimumFreeStorageMb in 1L..1048576L) { "Model $id has an invalid free-storage requirement." }
            require(runtime.matches(Regex("[a-zA-Z0-9._+-]{1,64}"))) { "Model $id has an invalid runtime identifier." }
            require(format.matches(Regex("[a-zA-Z0-9._+-]{1,64}"))) { "Model $id has an invalid model format." }
            require(modality.matches(Regex("[a-zA-Z0-9._+-]{1,64}"))) { "Model $id has an invalid modality." }
            require(licenseId.isNotBlank()) { "Model $id has no licence identifier." }
            require(licenseUri.scheme == "https" && !licenseUri.host.isNullOrBlank()) {
                "Model $id must include an HTTPS licence reference."
            }
            require(minimumAndroidApi >= 26) { "Model $id requires an unsupported Android API." }
            require(family.isNotBlank()) { "Model $id has no family classification." }

            val abisJson = item.optJSONArray("supported_abis")
            val abis = buildSet {
                if (abisJson != null) {
                    for (abiIndex in 0 until abisJson.length()) {
                        val abi = abisJson.getString(abiIndex).trim()
                        require(abi.matches(Regex("[a-zA-Z0-9._-]{1,64}"))) {
                            "Model $id has an invalid ABI entry."
                        }
                        add(abi)
                    }
                }
            }

            if (Build.VERSION.SDK_INT < minimumAndroidApi) continue
            if (abis.isNotEmpty() && abis.none { it in Build.SUPPORTED_ABIS }) continue

            val pack = ModelPack(
                id = id,
                version = version,
                fileName = fileName,
                downloadUrl = downloadUrl,
                expectedSha256 = sha256,
                expectedBytes = expectedBytes,
                minimumFreeBytes = minimumFreeStorageMb * 1024L * 1024L
            )
            verified += VerifiedModelPack(
                pack, licenseId, licenseUrl, minimumAndroidApi, abis, family, autoInstall,
                minimumRamMb, recommendedRamMb, minimumFreeStorageMb, runtime, format, modality
            )
        }

        return verified
    }
}
