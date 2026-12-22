#!/bin/sh
# `sumoserve` inside the container: the Terminal, with the address and the API key of the server this container runs, so that
# `docker exec <name> sumoserve monitor --once`, `sumoserve status` and `sumoserve connect opencode` work without typing either.
# A key or address you set yourself (SUMOSERVE_API_KEY, SUMOSERVE_URL, --url) always wins.
KEY_FILE="${SUMOSERVE_KEY_FILE:-/data/state/api-key}"
if [ -z "${SUMOSERVE_API_KEY:-}" ] && [ -r "$KEY_FILE" ]; then
  SUMOSERVE_API_KEY=$(cat "$KEY_FILE"); export SUMOSERVE_API_KEY
fi
SUMOSERVE_URL="${SUMOSERVE_URL:-http://127.0.0.1:${PORT:-8080}}"; export SUMOSERVE_URL
exec /opt/sumoserve/terminal/bin/sumoserve "$@"
