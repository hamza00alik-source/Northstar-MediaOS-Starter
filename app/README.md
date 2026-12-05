# Northstar Studio PWA preview

This is the first installable, responsive mobile/desktop interface for the shared Northstar story project format.

## Deploy free with GitHub Pages

1. Open the repository Settings → Pages.
2. Under Build and deployment, choose **GitHub Actions** as the source.
3. The `Northstar Studio PWA` workflow deploys the `app/` directory on changes.
4. Open the published HTTPS URL on Android or desktop. On Android use the browser menu → Install app / Add to Home screen. On desktop use the browser's install control when available.

## Current features

- Create and edit one local story project.
- Create character bibles with identity descriptions and a reference-asset ID plus SHA-256 checksum.
- Create locations, scenes, shot plans, costume assignments and predecessor links.
- Persist the current project in browser local storage.
- Export/import portable JSON to transfer a project between phone and laptop.
- Create an AES-256-GCM encrypted project backup, including locally stored character reference images, using a passphrase-derived key (PBKDF2-SHA256, 310,000 iterations). Restore decrypts the backup and verifies each reference image SHA-256 before saving.
- Cache the app shell for offline reopening after the first successful load.

## Current limitations

- No automatic cloud sync or shared account yet. Transfer is manual. Encrypted backups protect project data and embedded reference images in transit or at rest in the backup file, but users must transfer the file themselves and keep the passphrase safe.
- Reference images themselves are not embedded or uploaded; only asset IDs and checksums are recorded.
- No video generation, model downloads, AI screenplay generation, pixel-level continuity evaluation, or timeline editor is connected yet.
- The Rust core and SQLite Learning Core are separate from this browser preview; the bridge/API is a future integration step.
- The PWA needs an HTTPS host for installation and service-worker support. GitHub Pages is free but is a hosted website, not local model inference.

Do not put confidential scripts or private reference material on a shared/public repository. Project data currently stays in the browser unless the user exports it. The encrypted backup requires a modern browser with Web Crypto in a secure context (HTTPS). Losing its passphrase makes the backup unrecoverable. This is password-based file encryption, not automatic device synchronization or a substitute for a managed account.
