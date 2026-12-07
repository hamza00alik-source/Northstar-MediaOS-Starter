# Android app updates and data preservation

## The important rule

Do not uninstall Northstar to install an update. Android supports in-place APK updates. If the package/application ID stays `ai.northstar.mediaos.debug` for debug builds (or `ai.northstar.mediaos` for release builds), the APK is signed with the same signing certificate, and the new `versionCode` is higher, Android replaces the installed app while retaining its app-private data:

- `filesDir` (including local MiniLab checkpoints)
- app databases (including the feedback journal)
- SharedPreferences
- app-private model files

Uninstalling is different: Android normally deletes these app-private files. Keep backups/export before any uninstall or signing-key migration.

## Current CI build status

- CI now accepts `northstarVersionCode` and `northstarVersionName` Gradle properties.
- GitHub Actions supplies its monotonically increasing `github.run_number`, so each CI APK gets a higher version code.
- The application ID and debug suffix are unchanged in the debug build.

## Critical signing requirement

Android rejects an in-place update if the signing certificate differs. GitHub-hosted CI machines can generate a different default debug keystore on different fresh runners. Therefore the current debug APK workflow is **not yet a safe guaranteed update channel** across CI runs.

Before promising one-tap APK updates, configure one persistent, protected signing key for the chosen distribution channel. Store the keystore and passwords only as protected GitHub Actions secrets; never commit the private key to this public repository. Keep the same key for every update. The existing installed CI APK may have been signed with an ephemeral key, so moving to the permanent key may require a one-time migration; export/backup any local data first.

## Distribution choices

1. **Google Play**: best consumer experience; Play App Signing handles signing and users can enable automatic updates. Requires a Play developer account and store release setup.
2. **GitHub Releases + in-app update prompt**: no paid hosting required. Northstar checks a release manifest, downloads the APK, verifies its SHA-256 and asks Android's Package Installer to apply the update. Android still requires user confirmation for ordinary sideloaded installs and the user may need to allow installs from Northstar. A stable signing key is mandatory.
3. **Manual APK replacement**: download and open the new APK without uninstalling; works only when package ID, signature and version code meet Android's update rules.

A normal Android app cannot silently install its own APK update on ordinary non-rooted phones. Play Store automatic updates are the practical hands-off path. A backend server is not required for GitHub Releases; GitHub can host the release metadata and APK.
