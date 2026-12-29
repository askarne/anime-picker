#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

PYTHON_BIN="${PYTHON_BIN:-python3}"
HOST="127.0.0.1"
PORT="${ANIME_PICKER_PORT:-8000}"
URL="http://${HOST}:${PORT}"
VENV="$ROOT/.venv"
RUN_DIR="$ROOT/.run"
PID_FILE="$RUN_DIR/anime-picker.pid"
LOG_FILE="$RUN_DIR/anime-picker.log"

if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
  echo "ERROR: python3 was not found. Install Python 3.11 or newer." >&2
  exit 1
fi

"$PYTHON_BIN" - <<'PY'
import sys
if sys.version_info < (3, 11):
    raise SystemExit("ERROR: Anime Picker requires Python 3.11 or newer.")
print(f"Python {sys.version.split()[0]} detected.")
PY

mkdir -p "$RUN_DIR"

# Bootstrap a local, ignored .env file from the safe template when missing.
if [[ ! -f "$ROOT/.env" && -f "$ROOT/.env.example" ]]; then
  cp "$ROOT/.env.example" "$ROOT/.env"
  chmod 600 "$ROOT/.env"
  echo "Created .env from .env.example. Add your provider keys at /settings or edit .env."
fi

if [[ -f "$PID_FILE" ]]; then
  old_pid="$(cat "$PID_FILE" 2>/dev/null || true)"
  if [[ "$old_pid" =~ ^[0-9]+$ ]] && kill -0 "$old_pid" 2>/dev/null; then
    old_args="$(ps -p "$old_pid" -o args= 2>/dev/null || true)"
    if [[ "$old_args" == *"uvicorn anime_picker.main:app"* ]]; then
      echo "Anime Picker is already running: $URL (PID $old_pid)"
      exit 0
    fi
  fi
  rm -f "$PID_FILE"
fi

if command -v curl >/dev/null 2>&1 && curl --silent --fail "$URL/healthz" >/dev/null 2>&1; then
  echo "ERROR: $URL is already serving a response; refusing to start a second instance." >&2
  exit 1
fi

if [[ ! -x "$VENV/bin/python" ]]; then
  "$PYTHON_BIN" -m venv "$VENV"
fi

echo "Installing/updating Anime Picker in the local virtual environment..."
"$VENV/bin/python" -m pip install -e .

export ANIME_PICKER_ALLOWED_HOSTS="${ANIME_PICKER_ALLOWED_HOSTS:-localhost,127.0.0.1}"
export ANIME_PICKER_SEARCH_MAX_CONCURRENCY="${ANIME_PICKER_SEARCH_MAX_CONCURRENCY:-2}"

nohup "$VENV/bin/uvicorn" anime_picker.main:app \
  --host "$HOST" --port "$PORT" --workers 1 \
  >>"$LOG_FILE" 2>&1 </dev/null &
app_pid=$!
printf '%s\n' "$app_pid" > "$PID_FILE"

ready=0
for _ in $(seq 1 30); do
  if ! kill -0 "$app_pid" 2>/dev/null; then
    break
  fi
  if "$VENV/bin/python" - "$URL/healthz" <<'PY' >/dev/null 2>&1
import sys, urllib.request
with urllib.request.urlopen(sys.argv[1], timeout=1) as response:
    raise SystemExit(0 if response.status == 200 else 1)
PY
  then
    ready=1
    break
  fi
  sleep 1
done

if [[ "$ready" != 1 ]]; then
  echo "ERROR: Anime Picker did not become ready. Recent log output:" >&2
  tail -n 60 "$LOG_FILE" >&2 || true
  kill "$app_pid" 2>/dev/null || true
  rm -f "$PID_FILE"
  exit 1
fi

echo "Anime Picker is running at $URL"
echo "Log: $LOG_FILE"
if command -v xdg-open >/dev/null 2>&1; then
  xdg-open "$URL" >/dev/null 2>&1 &
fi
