#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
PID_FILE="$ROOT/.run/anime-picker.pid"

if [[ ! -f "$PID_FILE" ]]; then
  echo "Anime Picker is not running (no PID file)."
  exit 0
fi

app_pid="$(cat "$PID_FILE" 2>/dev/null || true)"
if [[ ! "$app_pid" =~ ^[0-9]+$ ]] || ! kill -0 "$app_pid" 2>/dev/null; then
  rm -f "$PID_FILE"
  echo "Removed stale PID file; Anime Picker was not running."
  exit 0
fi

app_args="$(ps -p "$app_pid" -o args= 2>/dev/null || true)"
if [[ "$app_args" != *"uvicorn anime_picker.main:app"* ]]; then
  echo "ERROR: PID $app_pid does not look like the Anime Picker Uvicorn process; refusing to stop it." >&2
  exit 1
fi

kill "$app_pid"
for _ in $(seq 1 10); do
  if ! kill -0 "$app_pid" 2>/dev/null; then
    rm -f "$PID_FILE"
    echo "Anime Picker stopped."
    exit 0
  fi
  sleep 1
done

echo "Uvicorn did not stop gracefully; sending SIGKILL."
kill -9 "$app_pid" 2>/dev/null || true
rm -f "$PID_FILE"
echo "Anime Picker stopped."
