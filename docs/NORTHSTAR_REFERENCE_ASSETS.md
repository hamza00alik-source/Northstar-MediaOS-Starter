# Northstar Reference Asset Pipeline (Preview)

## Implemented in the browser studio

- Character reference images are selected from the device and stored in IndexedDB.
- The studio calculates SHA-256 locally using the Web Crypto API.
- The character bible stores the asset ID and digest; the image is previewed in the character library.
- Portable JSON export embeds referenced image data as data URLs in a `portable_assets` array.
- Import verifies every embedded image's SHA-256 before saving it into the local asset store.
- The asset store is local to the browser profile. It is not automatically synchronized or uploaded.
- Image selection is limited to 15 MB per file in this preview.

## Important limitations

- This is browser-local asset storage, not a server or shared cloud drive.
- JSON exports containing images can become large. Keep reference images reasonably sized.
- Only character references are wired into the current form. Costume and location reference management remains future work.
- The Rust story model remains the authoritative domain contract; this browser preview still needs a formal schema compatibility test and a native Rust/WASM bridge.
- Clearing browser site data can erase the local IndexedDB copy. Export portable projects regularly.

## Privacy and external processing

No provider is called when an image is selected, hashed, previewed, exported, or imported. A future generation adapter must request explicit approval before sending any reference image to a hosted provider.
