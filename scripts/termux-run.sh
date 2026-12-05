#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

ROOT="$HOME/Northstar-MediaOS-Starter"
if [ ! -d "$ROOT/.venv" ]; then
  echo "Northstar is not installed. Run: bash $ROOT/scripts/termux-setup.sh"
  exit 1
fi

cd "$ROOT"
. .venv/bin/activate
mkdir -p "$HOME/.northstar"
export MEDIAOS_DB_PATH="$HOME/.northstar/mediaos.db"
export AGNES_BASE_URL="https://apihub.agnes-ai.com/v1"

echo "Northstar will listen only on this phone (127.0.0.1)."
echo "The API key is read silently and is not written to a file."
read -r -s -p "Agnes API key (leave blank to run without hosted generation): " AGNES_API_KEY
echo
export AGNES_API_KEY

if [ -n "$AGNES_API_KEY" ]; then
  export MEDIAOS_AGNES_CLOUD_ENABLED=true
  read -r -p "Have you reviewed the current Agnes terms and confirmed your intended use is allowed? (yes/no): " TERMS_OK
  if [ "$TERMS_OK" = "yes" ]; then
    export MEDIAOS_AGNES_TERMS_REVIEWED=true
    read -r -p "Does your account/plan explicitly permit your intended commercial use? (yes/no): " COMMERCIAL_OK
    if [ "$COMMERCIAL_OK" = "yes" ]; then
      export MEDIAOS_AGNES_COMMERCIAL_USE_ALLOWED=true
    else
      export MEDIAOS_AGNES_COMMERCIAL_USE_ALLOWED=false
    fi
  else
    export MEDIAOS_AGNES_TERMS_REVIEWED=false
    export MEDIAOS_AGNES_COMMERCIAL_USE_ALLOWED=false
  fi
else
  export MEDIAOS_AGNES_CLOUD_ENABLED=false
  export MEDIAOS_AGNES_TERMS_REVIEWED=false
  export MEDIAOS_AGNES_COMMERCIAL_USE_ALLOWED=false
fi

echo "Opening local API at http://127.0.0.1:8000/docs"
echo "Keep this Termux session open. Press Ctrl+C to stop."
exec uvicorn mediaos.api:app --host 127.0.0.1 --port 8000
