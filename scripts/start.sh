#!/usr/bin/env bash
# Starts the whole voicebot: the web app, API and speech-to-text in Docker
# (http://localhost:8080), and, on a Mac with Xcode, the iOS app in the simulator.
#
# Usage, from anywhere in the repo:  scripts/start.sh
#   --web-only   skip the iOS app even if Xcode is there
# Pick a simulator with IOS_SIMULATOR (see src/frontend/README.md, Mobile app).
#
# Docker runs Linux containers, so Xcode cannot run inside docker compose: the iOS part
# runs on the Mac itself (npm run ios:live in src/frontend). Ctrl+C stops both.
set -euo pipefail
cd "$(dirname "$0")/.."

web_only=false
[[ "${1:-}" == "--web-only" ]] && web_only=true

if $web_only || [[ "$(uname)" != Darwin ]] || ! xcodebuild -version >/dev/null 2>&1; then
  $web_only || echo "Xcode not found: starting the web app only."
  exec docker compose up --build
fi

docker compose up --build --detach
trap 'docker compose stop' EXIT
echo "Web app: http://localhost:8080. Starting the iOS app in the simulator…"
cd src/frontend
[[ -d node_modules ]] || npm install
npm run ios:live
