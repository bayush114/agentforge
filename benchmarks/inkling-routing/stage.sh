#!/bin/bash
# Stage one experimental model outside of the installed application.
set -euo pipefail
umask 077
if [[ "$#" != 3 ]]; then
    echo "Usage: stage.sh <normal|brief|compact> <verified-assets> <new-app-path>" >&2
    exit 2
fi
profile="$1"
assets="$2"
app="$3"
here="$(cd "$(dirname "$0")" && pwd)"
case "$profile" in normal|brief|compact) ;; *) exit 2 ;; esac
mode="$profile"
if [[ "$profile" == compact ]]; then mode=normal; fi
bash "$here/../phase-diagnostics/stage.sh" inkling "$mode" "$assets" "$app"
if [[ "$profile" == compact ]]; then
    python3 -BI - "$app/Contents/Resources/pilot/native.py" <<'PY'
import sys
from pathlib import Path

path = Path(sys.argv[1])
source = path.read_text()
old = "self.capacity = 6144 if experts or self.key == \"gem-compact\" else 10240"
new = "self.capacity = 4096 if self.key == \"gem-compact\" else (6144 if experts else 10240)"
if source.count(old) != 1:
    raise SystemExit("The staged native adapter does not match the verified bundle")
path.write_text(source.replace(old, new))
PY
fi
cmp "$HOME/Applications/AgentForge.app/Contents/Resources/pilot/worker.sb" "$app/Contents/Resources/pilot/worker.sb"
