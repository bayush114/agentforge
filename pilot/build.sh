#!/bin/bash
# Build a self-contained UI bundle. Dependencies and weights stay outside the bundle.
set -euo pipefail
cd "$(dirname "$0")/.."
dest="${1:-$HOME/Applications}"
mkdir -p "$dest"
app="$dest/AgentForge.app"
if [[ -e "$app" ]]; then echo "Quit and move the previous AgentForge.app aside before installing." >&2; exit 1; fi
work="$(mktemp -d)"
bundle="$work/AgentForge.app"
out="$bundle/Contents"
mkdir -p "$out/MacOS" "$out/Resources/pilot" "$out/Resources/agentforge"
flags=()
id=personal.agentforge.desktop
if [[ "${2:-}" == "--smoke" ]]; then flags=(-D SMOKE pilot/Smoke.swift); id=personal.agentforge.smoke; fi
swiftc -swift-version 5 -target "$(uname -m)-apple-macosx14.0" pilot/App.swift pilot/Session.swift pilot/Repository.swift ${flags[@]+"${flags[@]}"} -o "$out/MacOS/AgentForge"
cp pilot/{worker,checks,native,structured,grounding,references,conversation}.py pilot/reference_notes.json pilot/worker.sb "$out/Resources/pilot"
cp agentforge/{__init__,model,evidence,retrieval}.py "$out/Resources/agentforge"
swift pilot/Icon.swift "$work/mark.png"
icons="$work/mark.iconset"
mkdir "$icons"
for k in 16 32 128 256 512; do
  sips -s format png -z "$k" "$k" "$work/mark.png" --out "$icons/icon_${k}x${k}.png" >/dev/null
  sips -s format png -z "$((k*2))" "$((k*2))" "$work/mark.png" --out "$icons/icon_${k}x${k}@2x.png" >/dev/null
done
iconutil --convert icns "$icons" --output "$out/Resources/mark.icns"
cat > "$out/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0"><dict>
<key>CFBundleExecutable</key><string>AgentForge</string>
<key>CFBundleIdentifier</key><string>$id</string>
<key>CFBundleName</key><string>AgentForge</string>
<key>CFBundleDisplayName</key><string>AgentForge</string>
<key>CFBundleIconFile</key><string>mark</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>2.4.1</string>
<key>CFBundleVersion</key><string>6</string>
<key>LSMinimumSystemVersion</key><string>14.0</string>
<key>NSHighResolutionCapable</key><true/>
<key>NSPrincipalClass</key><string>NSApplication</string>
</dict></plist>
PLIST
codesign -s - --timestamp=none "$bundle"
codesign --verify --strict "$bundle"
mv "$bundle" "$app"
echo "Built $app"
