# Android / Termux Runtime Preflight (Experimental)

**Status: not yet tested on the owner's phone.** This is a diagnostic step, not a claim that Northstar MediaOS or Agnes is Android-supported.

## Why test this?

Agnes documents Python 3.10+ and FFmpeg for a manual install, and says its AI compute runs in the cloud. Its published setup guidance describes desktop operating systems; Android/Termux is not an officially confirmed target. Termux can provide Python on Android, and its package ecosystem includes FFmpeg, but that does not prove the complete Agnes/MediaOS dependency stack works on a particular phone.

## Safe preflight

1. Install Termux only from its official distribution source if it is not already installed. Do not use an unofficial APK mirror.
2. In Termux, run:

   ```sh
   pkg update
   pkg install git
   git clone https://github.com/hamza00alik-source/Northstar-MediaOS-Starter.git
   cd Northstar-MediaOS-Starter
   bash scripts/android-termux-preflight.sh
   ```

   The package commands above are user-run setup steps; the diagnostic script itself does not install anything.
3. Share the complete diagnostic output here, after checking it contains no private information.

## What the script checks

- Android release, SDK and CPU architecture (when Termux exposes them)
- Python, pip, FFmpeg, FFprobe, Git and Node availability
- Presence of selected Python modules (without installing them)
- Available RAM and free storage
- Termux environment markers

It does **not** read API keys, inspect private app data, make network calls, install packages, modify configuration, launch a server, or submit a video-generation request.

## Decision gates after the report

- **Architecture and storage:** determine whether a local Python environment is plausible.
- **Python and dependencies:** check whether MediaOS dependencies can be installed from Termux packages/wheels without unsupported workarounds.
- **FFmpeg/FFprobe:** confirm the media pipeline's local tooling.
- **Thermal and memory stability:** a successful import check is not proof the phone can reliably render video.
- **Network binding:** keep MediaOS bound to localhost only. Do not expose its unauthenticated API to the LAN or internet.
- **Agnes:** even if the local server runs, generation still requires an Agnes API key and separate review of current upstream service terms, data handling and commercial-use permissions, plus explicit approval before any external generation.

## Current conclusion

Termux is a **test candidate**, not a supported deployment. Agnes's no-GPU claim refers to cloud inference; it does not mean the phone performs model inference or that the local application is guaranteed to run on Android. No public hosting, paid service, credentials, provider gates, or external generation are enabled by this preflight.
