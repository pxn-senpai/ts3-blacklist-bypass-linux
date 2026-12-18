#!/usr/bin/env bash
# Install TS3 Blacklist Bypass for all users on Linux.
set -euo pipefail

APP_ID="ts3-bypass-gui"
APP_TITLE="TS3 Blacklist Bypass"
SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DESTDIR="${DESTDIR:-}"
PREFIX="${PREFIX:-/usr/local}"

OPT_DIR="${DESTDIR}/opt/${APP_ID}"
BIN_PATH="${DESTDIR}${PREFIX}/bin/${APP_ID}"
DESKTOP_DIR="${DESTDIR}/usr/share/applications"
DESKTOP_FILE="${DESKTOP_DIR}/${APP_ID}.desktop"
ICON_DIR="${DESTDIR}/usr/share/icons/hicolor/scalable/apps"
ICON_FILE="${ICON_DIR}/${APP_ID}.svg"

if [ -z "$DESTDIR" ] && [ "$(id -u)" -ne 0 ]; then
    echo "Run the installer as root:" >&2
    echo "  sudo ./install.sh" >&2
    exit 1
fi

ensure_python() {
    if ! command -v python3 >/dev/null 2>&1; then
        echo "python3 is required. Install Python 3.8 or newer and run this script again." >&2
        exit 1
    fi
    if python3 -c "import tkinter" >/dev/null 2>&1; then
        return 0
    fi
    echo "Tkinter is missing. Trying to install it with the system package manager..."
    if command -v apt-get >/dev/null 2>&1; then
        apt-get install -y python3-tk && python3 -c "import tkinter" >/dev/null 2>&1 && return 0
    elif command -v dnf >/dev/null 2>&1; then
        dnf install -y python3-tkinter && python3 -c "import tkinter" >/dev/null 2>&1 && return 0
    elif command -v pacman >/dev/null 2>&1; then
        pacman -S --noconfirm tk && python3 -c "import tkinter" >/dev/null 2>&1 && return 0
    fi
    echo "Could not install Tkinter. Install the python3-tk package (or equivalent) and run again." >&2
    exit 1
}

if [ -z "$DESTDIR" ]; then
    ensure_python
    if ! command -v pkexec >/dev/null 2>&1; then
        echo "Note: pkexec was not found. The app uses pkexec to show the admin password dialog."
        echo "      Install the polkit package to get the password dialog."
    fi
fi

echo "Installing ${APP_TITLE}..."
install -d "$OPT_DIR" "$(dirname "$BIN_PATH")" "$DESKTOP_DIR" "$ICON_DIR"
install -m 755 "$SRC_DIR/ts3_bypass_gui.py" "$OPT_DIR/ts3_bypass_gui.py"
install -m 755 "$SRC_DIR/uninstall.sh" "$OPT_DIR/uninstall.sh"
install -m 644 "$SRC_DIR/assets/${APP_ID}.svg" "$ICON_FILE"

cat > "$BIN_PATH" <<EOF
#!/bin/sh
exec python3 /opt/${APP_ID}/ts3_bypass_gui.py "\$@"
EOF
chmod 755 "$BIN_PATH"

sed "s|@EXEC@|${PREFIX}/bin/${APP_ID}|g" "$SRC_DIR/packaging/${APP_ID}.desktop.in" > "$DESKTOP_FILE"
chmod 644 "$DESKTOP_FILE"

if [ -z "$DESTDIR" ]; then
    if command -v update-desktop-database >/dev/null 2>&1; then
        update-desktop-database -q "$DESKTOP_DIR" || true
    fi
    if command -v gtk-update-icon-cache >/dev/null 2>&1; then
        gtk-update-icon-cache -q -t /usr/share/icons/hicolor 2>/dev/null || true
    fi
fi

echo "Installed."
echo "  Launcher: ${PREFIX}/bin/${APP_ID}"
echo "  App menu: '${APP_TITLE}'"
echo "  Files:    ${OPT_DIR}"
echo "Remove it later with: sudo /opt/${APP_ID}/uninstall.sh"
