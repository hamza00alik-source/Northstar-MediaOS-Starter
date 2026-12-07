# Android app updates and data preservation

## In-place updates
Do not uninstall Northstar to install an update. Android can replace an installed APK while retaining app-private data when the application ID is unchanged, the new APK is signed by the same certificate (or a valid signing-key rotation lineage), and the new APK has a higher versionCode.

App-private files, databases, SharedPreferences and model files normally remain in place during a valid in-place update. Uninstalling normally deletes them. Back up important data before uninstalling, changing signing identity, clearing app storage or switching from debug to release.

## Current debug CI
- The debug APK is built on relevant pushes, pull requests and manual workflow dispatch.
- CI assigns monotonically increasing version codes using github.run_number.
- Debug uses the Android debug signing configuration. GitHub-hosted runners may create a different ephemeral debug key on separate runs, so consecutive debug artifacts are not guaranteed to update one another.
- Do not treat debug APKs as a stable update channel.

## Stable release signing
The workflow now supports an explicitly requested signed release build. It is disabled by default and requires four GitHub Actions repository secrets:
1. NORTHSTAR_RELEASE_KEYSTORE_BASE64 — base64-encoded JKS/PKCS12 keystore bytes.
2. NORTHSTAR_RELEASE_STORE_PASSWORD — keystore password.
3. NORTHSTAR_RELEASE_KEY_ALIAS — signing key alias.
4. NORTHSTAR_RELEASE_KEY_PASSWORD — key password.

Generate the key once on a trusted device/computer, keep at least two secure offline backups, and never commit the keystore or passwords to Git. Add the four secrets under GitHub repository Settings → Secrets and variables → Actions. The release workflow writes the keystore only to the temporary CI runner directory and does not upload it as an artifact.

After secrets are configured, run Actions → Northstar Android APK → Run workflow and set release_apk=true. If any secret is missing, the release step fails rather than silently producing an unsigned release. Keep this exact keystore and alias for every future release. Loss of the key can permanently prevent in-place updates for existing release users.

Important: the previous debug APK has application ID ai.northstar.mediaos.debug; a production release uses ai.northstar.mediaos. Android treats them as separate apps. This first release installation is therefore a separate app install, not an in-place migration of debug app data. Keep the debug app installed until an explicit export/import migration has been implemented and tested.

## Model and app data preservation plan
- Store user projects, settings and training-feedback metadata in app-private persistent storage.
- Keep downloaded model packs in a separately managed app-private model directory and never delete them as part of a routine app update.
- Use explicit export/import for portable project data before changing package IDs or signing identities.
- Do not back up model weights by default: they are large, redistributable only under their individual licences, and can be re-downloaded. Back up user-created projects, metadata and checkpoints only when the user opts in.
- A successful APK build does not prove runtime migration safety. Test update-over-install with the same signing identity and verify databases, project files, feedback records and model indexes on physical devices before claiming it is safe.

## Distribution options
1. Google Play — supports automatic app updates and Play App Signing; store account and release setup are required.
2. GitHub Releases + update prompt — free hosting is possible. An in-app updater must verify signed release metadata and APK SHA-256, then invoke Android's package installer. Ordinary sideloaded installs still require user confirmation and may require allowing installs from Northstar.
3. Manual APK replacement — install the new APK over the old one without uninstalling, provided package ID, signature and version code match.

A normal non-rooted Android app cannot silently install its own APK update. Never ask users to uninstall an existing app as the routine update method.
