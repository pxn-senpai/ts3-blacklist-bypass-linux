#!/usr/bin/env bash
# Build a Debian/Ubuntu package: dist/ts3-bypass-gui_<version>_all.deb
set -euo pipefail

APP_ID="ts3-bypass-gui"
SRC_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VERSION="$(sed -n 's/^APP_VERSION = "\(.*\)"/\1/p' "$SRC_DIR/ts3_bypass_gui.py" | head -n 1)"
OUT_DIR="$SRC_DIR/dist"
STAGE="$OUT_DIR/stage"
DEB="$OUT_DIR/${APP_ID}_${VERSION}_all.deb"

if [ -z "$VERSION" ]; then
    echo "Could not read APP_VERSION from ts3_bypass_gui.py." >&2
    exit 1
fi
if ! command -v dpkg-deb >/dev/null 2>&1; then
    echo "dpkg-deb is required. Install the dpkg package and try again." >&2
    exit 1
fi

rm -rf "$STAGE" "$DEB"
install -d \
    "$STAGE/DEBIAN" \
    "$STAGE/opt/$APP_ID" \
    "$STAGE/usr/bin" \
    "$STAGE/usr/share/applications" \
    "$STAGE/usr/share/icons/hicolor/scalable/apps" \
    "$STAGE/usr/share/doc/$APP_ID"

install -m 755 "$SRC_DIR/ts3_bypass_gui.py" "$STAGE/opt/$APP_ID/ts3_bypass_gui.py"
install -m 755 "$SRC_DIR/uninstall.sh" "$STAGE/opt/$APP_ID/uninstall.sh"
install -m 644 "$SRC_DIR/assets/$APP_ID.svg" "$STAGE/usr/share/icons/hicolor/scalable/apps/$APP_ID.svg"
install -m 644 "$SRC_DIR/README.md" "$STAGE/usr/share/doc/$APP_ID/README.md"

cat > "$STAGE/usr/bin/$APP_ID" <<EOF
#!/bin/sh
exec python3 /opt/${APP_ID}/ts3_bypass_gui.py "\$@"
EOF
chmod 755 "$STAGE/usr/bin/$APP_ID"

sed "s|@EXEC@|/usr/bin/$APP_ID|g" "$SRC_DIR/packaging/$APP_ID.desktop.in" \
    > "$STAGE/usr/share/applications/$APP_ID.desktop"
chmod 644 "$STAGE/usr/share/applications/$APP_ID.desktop"

INSTALLED_SIZE="$(du -sk "$STAGE" | cut -f1)"
cat > "$STAGE/DEBIAN/control" <<EOF
Package: $APP_ID
Version: $VERSION
Section: net
Priority: optional
Architecture: all
Installed-Size: $INSTALLED_SIZE
Depends: python3 (>= 3.8), python3-tk, pkexec | policykit-1
Maintainer: TS3 Blacklist Bypass contributors <noreply@example.com>
Description: One-click TeamSpeak 3 blacklist bypass and cache cleaner
 Desktop app that adds the TeamSpeak 3 blacklist domains to /etc/hosts
 (with a backup) and clears the TeamSpeak 3 client cache with one click.
EOF

cat > "$STAGE/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database -q /usr/share/applications || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -q -t /usr/share/icons/hicolor 2>/dev/null || true
fi
exit 0
EOF
chmod 755 "$STAGE/DEBIAN/postinst"

dpkg-deb --build --root-owner-group "$STAGE" "$DEB"
rm -rf "$STAGE"
echo "Built: $DEB"
echo "Install it with: sudo apt install ./dist/${APP_ID}_${VERSION}_all.deb"
