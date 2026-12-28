#!/bin/bash
# Add observations to a disposable copy and byte-check the original worker policy.
set -euo pipefail
umask 077
if [[ "$#" != 4 ]]; then
    echo "Usage: stage.sh <qwen38|inkling> <normal|brief> <verified-assets> <new-app-path>" >&2
    exit 2
fi
profile="$1"
mode="$2"
assets="$3"
app="$4"
case "$profile" in qwen38|inkling) ;; *) exit 2 ;; esac
case "$mode" in normal|brief) ;; *) exit 2 ;; esac
here="$(cd "$(dirname "$0")" && pwd)"
bash "$here/../expanded-mac/stage_trial.sh" "$profile" "$assets" "$app"
resources="$app/Contents/Resources"
mv "$resources/pilot/worker.py" "$resources/pilot/diagnostic_trial_base.py"
cp "$here/worker.py" "$resources/pilot/worker.py"
printf '%s\n' "$mode" > "$resources/diagnostic-mode.txt"
cmp "$HOME/Applications/AgentForge.app/Contents/Resources/pilot/worker.sb" "$resources/pilot/worker.sb"
