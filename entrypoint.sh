#!/bin/bash
set -euo pipefail
umask 077
: "${VNC_PASSWORD:?VNC_PASSWORD must be configured}"
mkdir -p "$XDG_RUNTIME_DIR" "$HOME/.vnc" "$HOME/Downloads"
chmod 700 "$XDG_RUNTIME_DIR"
x11vnc -storepasswd "$VNC_PASSWORD" "$HOME/.vnc/passwd" >/dev/null
unset VNC_PASSWORD
children=()
cleanup() { trap - EXIT; kill "${children[@]}" 2>/dev/null || true; wait || true; }
trap cleanup EXIT
trap 'exit 0' TERM INT
Xvfb "$DISPLAY" -screen 0 "${DESKTOP_SIZE:-1440x900}x24" -nolisten tcp &
children+=("$!")
for attempt in {1..50}; do
    if xdpyinfo -display "$DISPLAY" >/dev/null 2>&1; then break; fi
    sleep 0.1
done
xdpyinfo -display "$DISPLAY" >/dev/null
fluxbox &
children+=("$!")
x11vnc -display "$DISPLAY" -localhost -rfbport 5900 -rfbauth "$HOME/.vnc/passwd" -forever -shared -noxdamage &
children+=("$!")
websockify --web=/usr/share/novnc 6080 localhost:5900 &
children+=("$!")
dbus-run-session -- webos-dev-manager &
children+=("$!")
wait -n "${children[@]}"
