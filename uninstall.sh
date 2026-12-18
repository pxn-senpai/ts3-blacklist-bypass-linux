#!/usr/bin/env bash
# Remove TS3 Blacklist Bypass. Run as root.
set -euo pipefail

APP_ID="ts3-bypass-gui"
PREFIX="${PREFIX:-/usr/local}"

if [ "$(id -u)" -ne 0 ]; then
    echo "Run as root: sudo $0" >&2
    exit 1
fi

rm -f "/usr/local/bin/${APP_ID}" "/usr/bin/${APP_ID}"
rm -f "${PREFIX}/bin/${APP_ID}"
rm -f "/usr/share/applications/${APP_ID}.desktop"
rm -f "/usr/share/icons/hicolor/scalable/apps/${APP_ID}.svg"
rm -rf "/opt/${APP_ID}"

if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database -q /usr/share/applications || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -q -t /usr/share/icons/hicolor 2>/dev/null || true
fi

echo "TS3 Blacklist Bypass was removed."
echo "The TeamSpeak 3 cache and the /etc/hosts backup (/etc/hosts.bak) were kept."
