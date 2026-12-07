# Northstar Android signing and safe updates

## Why signing matters

Android permits an APK to update an installed app only when the application ID and signing certificate match. A GitHub-hosted runner's automatically generated debug certificate is not a permanent identity. Do not expect APKs signed by different temporary runners to install over one another.

Northstar currently uses:
- Debug application ID: `ai.northstar.mediaos.debug`
- Release application ID: `ai.northstar.mediaos`

Debug and release APKs are different Android apps. A release APK does not update the debug app.

## Create one permanent signing key

Create a private Java keystore on a trusted device with Java's `keytool`. Example:

```sh
keytool -genkeypair -v \
  -keystore northstar-release.jks \
  -alias northstar \
  -keyalg RSA -keysize 4096 \
  -validity 10000
```

Choose strong, unique passwords and keep the keystore and passwords in a secure offline backup. Losing this keystore can permanently prevent future in-place updates signed with it. Never commit the keystore, paste it into chat, or upload it to a public repository.

Convert the keystore to a single-line Base64 value. On Linux/macOS:

```sh
base64 -w 0 northstar-release.jks
```

On systems where `-w` is unsupported, use:

```sh
base64 northstar-release.jks | tr -d '\n'
```

## Add GitHub Actions secrets

In the repository, open **Settings → Secrets and variables → Actions → New repository secret** and add:

| Secret name | Value |
|---|---|
| `NORTHSTAR_RELEASE_KEYSTORE_BASE64` | Entire Base64 output |
| `NORTHSTAR_RELEASE_STORE_PASSWORD` | Keystore password |
| `NORTHSTAR_RELEASE_KEY_ALIAS` | `northstar` (or the alias you chose) |
| `NORTHSTAR_RELEASE_KEY_PASSWORD` | Key password |

Do not put any secret value in source code, issues, pull requests, or chat.

## Build a signed release

After the secrets are configured, open **Actions → Northstar Android APK → Run workflow**, select `release_apk = true`, and run it. The workflow writes the decoded keystore only into the runner's temporary directory and uploads the signed release APK as an artifact.

The same configured keystore is used by Gradle for release signing. Keep the key permanently; do not generate a replacement for routine builds.

## Important migration warning for the currently installed debug app

The already-installed debug APK may have been signed with a temporary runner key. A newly configured permanent key will not match that certificate, so Android may reject an in-place update. Do not uninstall the current app until its Studio projects have been exported from **Studio → Backup** and the backup file has been checked.

Because debug and release use different application IDs, the release app also cannot directly replace the debug app. Keep the old app and its exported backup until the new signed app is installed and the backup has been successfully imported. Model files and every app setting are not currently included in the Studio backup.

## Architecture packaging

The Android Gradle configuration packages the native libraries for `arm64-v8a`, `armeabi-v7a`, and `x86_64`. Actual installation still depends on the device ABI and availability of every required native dependency. This does not guarantee support for every Android device.
