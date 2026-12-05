# Android / Termux setup (experimental)

This is the first Android backend setup path for Northstar. It is experimental and has **not** been tested on the user's Infinix handset. A successful install proves only that the control-plane API starts; it does not prove neural video generation, stable background execution, or Agnes account access.

## What the phone can do

- Host the Northstar FastAPI control plane on loopback.
- Keep the SQLite project/job database in the app's private Termux home directory.
- Hold the Agnes key in the running backend process environment, not in Git or browser JavaScript.
- Call the hosted Agnes Video 2.5 Flash API when the account, terms, commercial-use permission and current quota allow it.
- Use FFmpeg for supported local media assembly and technical inspection.

## What this does not do

- It does not run Wan, LTX, CogVideoX, Agnes Video 2.0 MoE, or another neural video model on Android.
- It does not guarantee that every Android device can install Pillow or all dependencies.
- It does not connect the separate Story & Character PWA (`app/`) to the backend yet. That PWA remains browser-local; encrypted project transfer is manual. The responsive MediaOS dashboard at `/dashboard` is connected to the backend.
- It does not provide automatic device sync, a background always-on service, or a one-tap APK.
- Agnes Flash's free promotion is limited-time and may have quota, eligibility or pricing changes. Verify your account before each production run.

## Install on Android

1. Install **Termux from F-Droid or the official Termux GitHub release**. Do not use the obsolete Play Store build.
2. Open Termux and run:

```bash
pkg update -y && pkg install -y git
git clone --branch feature/longform-timeline-compiler --single-branch https://github.com/hamza00alik-source/Northstar-MediaOS-Starter.git "$HOME/Northstar-MediaOS-Starter"
cd "$HOME/Northstar-MediaOS-Starter"
bash scripts/termux-setup.sh
```

3. Start the backend:

```bash
bash scripts/termux-run.sh
```

4. Keep Termux open. In the same phone's browser, visit **http://127.0.0.1:8000/dashboard** to use the responsive MediaOS production dashboard. Visit **http://127.0.0.1:8000/docs** only when you need the API reference. The dashboard and backend share the same local origin, so its production controls can call the local API without a cross-origin setup.

The setup installs only FastAPI, Uvicorn, Pydantic, Pillow and Android's FFmpeg package. It deliberately does not install Torch, CUDA, Diffusers or large model weights.

## Agnes key safety

- Enter the key only into the silent Termux prompt. Do not paste it into ChatGPT, GitHub, the PWA, screenshots or source code.
- The run script exports the key only into the backend process environment. It does not save the key in a config file.
- Stop the backend with Ctrl+C. Closing the Termux session ends that process environment.
- Only answer yes to the terms and commercial-use prompts after checking the current Agnes Platform terms and your own account permissions.
- Check current pricing/quota in https://platform.agnes-ai.com/ before generating. A free promotional price is not a permanent guarantee.

## Troubleshooting

- If `Pillow` fails to install, stop and share the final error text; do not try to install random binary wheels.
- If Termux reports insufficient storage or memory, stop. Do not download video model weights to this phone.
- If Android kills Termux in the background, reopen Termux and restart the backend. No always-on behavior is promised.
- To stop the backend, press Ctrl+C in the Termux session.

## Verification status

- Repository CI: Python, Rust core and MiniLab CPU workflows passed on the current PR head before this Android guide was added.
- Android install: not yet device-tested.
- Local API startup on the user's phone: not yet verified.
- Agnes live generation: not yet verified; requires the user's private key and explicit per-run approval.
- Neural MP4 output: none is claimed by this setup guide.

## Windows

Windows setup remains separate. Use the PowerShell instructions in [AGNES_CLOUD_INTEGRATION.md](AGNES_CLOUD_INTEGRATION.md). The Android and Windows projects can exchange encrypted project backups manually; automatic shared memory is not implemented.
