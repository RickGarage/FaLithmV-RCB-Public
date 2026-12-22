#!/usr/bin/env bash
# Runs a command; when it fails, shows the end of its output as an annotation on the run page and keeps the failure.
set -o pipefail
log=$(mktemp)
"$@" 2>&1 | tee "$log"
code=$?
if [ "$code" -ne 0 ]; then
  text=$(grep -vE ' \.\.\. ok$' "$log" | tail -c 3500 | sed 's/%/%25/g' | awk '{printf "%s%%0A", $0}')
  echo "::error title=$1 $2 $3 failed::$text"
fi
exit "$code"
