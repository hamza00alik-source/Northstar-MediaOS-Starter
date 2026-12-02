#!/data/data/com.termux/files/usr/bin/bash
# Northstar Android runtime preflight — read-only diagnostics.
# Does not install packages, change settings, contact services, or read secrets.
set +e

section() { printf '\n== %s ==\n' "$1"; }
check_cmd() {
  if command -v "$1" >/dev/null 2>&1; then
    printf 'FOUND  %-10s %s\n' "$1" "$(command -v "$1")"
    case "$1" in
      python|python3) "$1" --version 2>&1 ;;
      ffmpeg) "$1" -version 2>&1 | head -n 1 ;;
      ffprobe) "$1" -version 2>&1 | head -n 1 ;;
      node) "$1" --version 2>&1 ;;
      git) "$1" --version 2>&1 ;;
    esac
  else
    printf 'MISSING %s\n' "$1"
  fi
}

section "Platform"
printf 'uname: '; uname -a 2>/dev/null
printf 'architecture: '; uname -m 2>/dev/null
if command -v getprop >/dev/null 2>&1; then
  printf 'Android release: '; getprop ro.build.version.release
  printf 'Android SDK: '; getprop ro.build.version.sdk
  printf 'device model: '; getprop ro.product.model
else
  echo 'getprop: unavailable (not a standard Termux shell?)'
fi

section "Runtime tools"
for c in python python3 pip pip3 ffmpeg ffprobe git node; do check_cmd "$c"; done

section "Python package imports"
PY="$(command -v python3 || command -v python)"
if [ -n "$PY" ]; then
  "$PY" - <<'PY'
import importlib.util, sys
print("python:", sys.version.split()[0])
for name in ("fastapi", "uvicorn", "pydantic", "PIL", "httpx", "pytest"):
    print(("FOUND " if importlib.util.find_spec(name) else "MISSING ") + name)
PY
else
  echo "Python unavailable; package checks skipped."
fi

section "Memory"
if [ -r /proc/meminfo ]; then
  grep -E '^(MemTotal|MemAvailable|SwapTotal|SwapFree):' /proc/meminfo
else
  echo "/proc/meminfo unavailable"
fi

section "Storage"
df -h "$HOME" 2>/dev/null || df -h . 2>/dev/null

section "Termux environment"
printf 'PREFIX=%s\n' "${PREFIX:-not-set}"
printf 'HOME=%s\n' "${HOME:-not-set}"
printf 'TERMUX_VERSION=%s\n' "${TERMUX_VERSION:-not-set}"

section "Safety"
echo "Read-only check complete. No packages installed and no network requests made."
echo "Do not paste API keys, tokens, passwords, or private configuration into the report."
