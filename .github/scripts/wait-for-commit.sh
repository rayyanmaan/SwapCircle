#!/usr/bin/env bash
# Polls a JSON endpoint until its "commit" field equals the expected SHA.
# Usage: wait-for-commit.sh <url> <sha> [timeout-seconds]
set -euo pipefail
url="$1"
sha="$2"
timeout="${3:-1200}" # Docker builds plus a free-tier cold start can take a while
deadline=$((SECONDS + timeout))

while (( SECONDS < deadline )); do
  live=$(curl -fsS --max-time 30 "$url" 2>/dev/null \
    | python3 -c 'import json,sys; print(json.load(sys.stdin).get("commit") or "")' 2>/dev/null || true)
  if [[ "$live" == "$sha" ]]; then
    echo "$url is running $sha"
    exit 0
  fi
  echo "waiting: $url reports '${live:-no response}'"
  sleep 15
done

echo "::error::$url did not report commit $sha within ${timeout}s"
exit 1
