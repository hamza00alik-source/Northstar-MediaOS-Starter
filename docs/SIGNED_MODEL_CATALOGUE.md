# Northstar signed model catalogue

## Security contract

Northstar must never turn a research candidate into an installable model merely because a JSON file contains a URL. A model pack becomes eligible only after the app verifies a detached signature from a public key pinned in the Android build, then validates the pack metadata.

The current verifier uses ECDSA with SHA-256. The public key is an X.509 SubjectPublicKeyInfo DER encoding, represented as standard Base64. The signature is the DER-encoded ECDSA signature over the exact decoded payload bytes.

## Envelope

The downloaded envelope is UTF-8 JSON with two Base64 strings:

```json
{
  "payload": "BASE64_OF_EXACT_UTF8_PAYLOAD_BYTES",
  "signature": "BASE64_OF_DER_ECDSA_SIGNATURE"
}
```

The decoded payload is UTF-8 JSON:

```json
{
  "schema_version": 1,
  "models": [
    {
      "id": "northstar-small-planner",
      "family": "language-planner",
      "version": "1.0.0",
      "file_name": "northstar-small-planner.gguf",
      "download_url": "https://models.example.org/northstar-small-planner.gguf",
      "sha256": "64_HEX_CHAR_SHA256_DIGEST",
      "bytes": 123456789,
      "license_id": "LICENSE_IDENTIFIER",
      "license_url": "https://models.example.org/LICENSE",
      "minimum_android_api": 26,
      "supported_abis": ["arm64-v8a"],
      "auto_install_on_first_launch": true
    }
  ]
}
```

The example URL, digest and size are placeholders, not downloadable model metadata. The catalogue signer must include real values and verify redistribution rights for every weight file. At most one entry may set `auto_install_on_first_launch` to true, and it must belong to the `language-planner` family. The app downloads that single compatible starter model on first catalogue load; all other packs remain user-selected.

## Pinning the public key

The Android Gradle build accepts the public key through the `modelCatalogPublicKey` Gradle property:

```sh
gradle --no-daemon -PmodelCatalogPublicKey="$MODEL_CATALOG_PUBLIC_KEY" :app:assembleDebug
```

The private signing key must remain offline or in a protected signing environment and must never be committed to Git. Rotate keys only through a deliberate app update that pins the replacement key and handles transition safely.

## Current status

- The Android verifier is implemented and checks the detached signature before parsing pack metadata.
- It rejects an empty/unpinned public key, unsupported schema, invalid signatures, duplicate IDs, unsafe filenames, non-HTTPS URLs, invalid hashes/sizes and missing licence references.
- Device API and ABI constraints are applied before returning compatible entries.
- The build currently has an empty default public key. No signed catalogue, signing key, production manifest URL, real model URLs, sizes, hashes or licence approvals have been configured.
- Therefore **no model can yet be installed through this verifier**. The app must continue to show candidate-only states until the key and a real signed catalogue are provisioned.
- The verifier is not yet wired to a manifest fetcher, Model Center UI or ModelPackManager. Do not describe it as a complete model installer.

## Next integration steps

1. Generate an ECDSA P-256 signing keypair in a controlled environment; keep the private key offline.
2. Pin the Base64 X.509 public key in the Android release build.
3. Prepare a manifest only for model weights whose redistribution licence, attribution and intended Android use have been reviewed.
4. Sign the exact payload bytes and publish the envelope over HTTPS.
5. Add a bounded manifest fetch/cache layer, then pass only verifier-returned packs to ModelPackManager.
6. Add UI progress, post-download SHA-256 verification, cancellation/removal and model-runtime compatibility checks.
