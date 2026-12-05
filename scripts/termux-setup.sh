#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

echo "Northstar Android setup (experimental)"
echo "This installs the control-plane backend only. It does NOT install a neural video model."
pkg update -y
pkg upgrade -y
pkg install -y git python ffmpeg clang make pkg-config rust libjpeg-turbo zlib

if [ ! -d "$HOME/Northstar-MediaOS-Starter/.git" ]; then
  git clone --branch feature/longform-timeline-compiler --single-branch https://github.com/hamza00alik-source/Northstar-MediaOS-Starter.git "$HOME/Northstar-MediaOS-Starter"
else
  echo "Existing Northstar checkout found; leaving it unchanged."
fi

cd "$HOME/Northstar-MediaOS-Starter"
python -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip setuptools wheel
# Install runtime dependencies without optional Torch/Diffusers extras.
python -m pip install "fastapi>=0.110,<0.120" "uvicorn>=0.27,<1.0" "pydantic>=2.6,<3.0" "Pillow>=10,<13"

mkdir -p "$HOME/.northstar"
echo
echo "Setup complete."
echo "Start Northstar with: bash scripts/termux-run.sh"
echo "If a package fails to build, stop here; do not install random model/GPU packages."
