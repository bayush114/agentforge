#!/bin/bash
# Assemble one disposable read-only model worker from explicitly verified local files.
set -euo pipefail
umask 077
if [[ "$#" != 3 ]]; then
    echo "Usage: stage_trial.sh <qwen4|qwen38|inkling> <prepared-assets-dir> <new-app-path>" >&2
    exit 2
fi
profile="$1"
assets="$2"
trial="$3"
here="$(cd "$(dirname "$0")" && pwd)"
installed="$HOME/Applications/AgentForge.app"

case "$profile" in
    qwen4) artifact="$assets/qwen4.litertlm" ;;
    qwen38) artifact="$assets/qwen38.gguf" ;;
    inkling) artifact="$assets/inkling.gguf" ;;
    *) echo "Unknown study profile" >&2; exit 2 ;;
esac
test -f "$artifact" && test ! -L "$artifact"
test ! -e "$trial"
/usr/bin/codesign --verify --strict "$installed"
resources="$trial/Contents/Resources"
mkdir -p "$resources"
ditto "$installed/Contents/Resources" "$resources"
printf '%s\n' "$profile" > "$resources/profile.txt"
mv "$resources/pilot/worker.py" "$resources/pilot/base_worker.py"
cp "$here/trial_worker.py" "$resources/pilot/worker.py"
if [[ "$profile" == qwen4 ]]; then
    ditto "$assets/lite-vendor" "$resources/lite-vendor"
    cp -c "$artifact" "$resources/qwen4.litertlm"
else
    /usr/bin/codesign --verify --strict "$assets/gguf-engine/inference.dylib"
    ditto "$assets/gguf-engine" "$resources/trial-engine"
    cp -c "$artifact" "$resources/trial-engine/gem12.gguf"
fi
cmp "$installed/Contents/Resources/pilot/worker.sb" "$resources/pilot/worker.sb"
