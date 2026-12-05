#!/bin/bash

set -e

NAME="zorin-icon-settings"
VERSION="3.0.0"
ARCH="all"
PKG="${NAME}_${VERSION}_${ARCH}"

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
OUTDIR="${ROOT_DIR}/dist"
TMPBUILD="$(mkdir -p "${HOME}/.cache" && mktemp -d "${HOME}/.cache/${NAME}.XXXXXX")"
PKGDIR="${TMPBUILD}/${PKG}"

run_dpkg_deb() {
    if command -v dpkg-deb >/dev/null 2>&1; then
        dpkg-deb "$@"
        return
    fi

    if command -v flatpak-spawn >/dev/null 2>&1; then
        flatpak-spawn --host dpkg-deb "$@"
        return
    fi

    echo "dpkg-deb not found" >&2
    exit 127
}

echo "==> Building ${PKG}.deb"
mkdir -p "${OUTDIR}"

install -d "${PKGDIR}/DEBIAN"
install -d "${PKGDIR}/usr/lib/${NAME}"
install -d "${PKGDIR}/usr/bin"
install -d "${PKGDIR}/usr/share/applications"
install -d "${PKGDIR}/usr/share/doc/${NAME}"
install -d "${PKGDIR}/usr/share/icons/hicolor/scalable/apps"
install -d "${PKGDIR}/usr/share/icons/hicolor/64x64/apps"
install -d "${PKGDIR}/usr/share/icons/hicolor/128x128/apps"

install -m 644 "${ROOT_DIR}/backend.py" "${PKGDIR}/usr/lib/${NAME}/backend.py"
install -m 644 "${ROOT_DIR}/applications.py" "${PKGDIR}/usr/lib/${NAME}/applications.py"
install -m 644 "${ROOT_DIR}/autostart.py" "${PKGDIR}/usr/lib/${NAME}/autostart.py"
install -m 644 "${ROOT_DIR}/constants.py" "${PKGDIR}/usr/lib/${NAME}/constants.py"
install -m 644 "${ROOT_DIR}/desktop_entries.py" "${PKGDIR}/usr/lib/${NAME}/desktop_entries.py"
install -m 644 "${ROOT_DIR}/desktop_layouts.py" "${PKGDIR}/usr/lib/${NAME}/desktop_layouts.py"
install -m 644 "${ROOT_DIR}/desktop_watcher.py" "${PKGDIR}/usr/lib/${NAME}/desktop_watcher.py"
install -m 644 "${ROOT_DIR}/i18n.py" "${PKGDIR}/usr/lib/${NAME}/i18n.py"
install -m 644 "${ROOT_DIR}/layout_store.py" "${PKGDIR}/usr/lib/${NAME}/layout_store.py"
install -m 644 "${ROOT_DIR}/main.py" "${PKGDIR}/usr/lib/${NAME}/main.py"
install -m 644 "${ROOT_DIR}/preferences.py" "${PKGDIR}/usr/lib/${NAME}/preferences.py"
install -m 644 "${ROOT_DIR}/theme.py" "${PKGDIR}/usr/lib/${NAME}/theme.py"
install -m 644 "${ROOT_DIR}/ui.py" "${PKGDIR}/usr/lib/${NAME}/ui.py"
install -m 755 "${ROOT_DIR}/zorin-icon-settings.py" "${PKGDIR}/usr/lib/${NAME}/zorin-icon-settings.py"
install -m 755 "${ROOT_DIR}/packaging/lock-screen-helper.py" "${PKGDIR}/usr/lib/${NAME}/zorin-lock-screen-helper"
cp -r "${ROOT_DIR}/studio" "${PKGDIR}/usr/lib/${NAME}/studio"
find "${PKGDIR}/usr/lib/${NAME}/studio" -type d -name "__pycache__" -prune -exec rm -rf {} +
install -d "${PKGDIR}/usr/lib/${NAME}/vendor/managed_extensions"
cp -r "${ROOT_DIR}/vendor/managed_extensions/lock-power@aliafacan.dev" "${PKGDIR}/usr/lib/${NAME}/vendor/managed_extensions/"
install -m 644 "${ROOT_DIR}/LICENSE" "${PKGDIR}/usr/share/doc/${NAME}/LICENSE"

# Bundle vendored zorin-ui-kit (MIT, core + gtk3 + _tokens only, no GTK4 dependency)
UI_KIT_SRC="${ROOT_DIR}/vendor/zorin_ui"
if [ ! -d "${UI_KIT_SRC}" ]; then
    echo "ERROR: Missing vendored zorin_ui at ${UI_KIT_SRC}" >&2
    exit 1
fi
mkdir -p "${PKGDIR}/usr/lib/${NAME}/zorin_ui"
cp "${UI_KIT_SRC}/__init__.py" "${UI_KIT_SRC}/py.typed" "${PKGDIR}/usr/lib/${NAME}/zorin_ui/"
cp -r "${UI_KIT_SRC}/core" "${UI_KIT_SRC}/gtk3" "${UI_KIT_SRC}/_tokens" "${PKGDIR}/usr/lib/${NAME}/zorin_ui/"
find "${PKGDIR}/usr/lib/${NAME}/zorin_ui" -type d -name "__pycache__" -prune -exec rm -rf {} +
install -m 644 "${UI_KIT_SRC}/LICENSE" "${PKGDIR}/usr/share/doc/${NAME}/LICENSE.zorin-ui-kit"
install -m 644 "${ROOT_DIR}/assets/zorin-desktop-studio.svg" "${PKGDIR}/usr/share/icons/hicolor/scalable/apps/zorin-desktop-studio.svg"
if [ -f "${ROOT_DIR}/assets/zorin-desktop-studio-64.png" ]; then
    install -m 644 "${ROOT_DIR}/assets/zorin-desktop-studio-64.png" "${PKGDIR}/usr/share/icons/hicolor/64x64/apps/zorin-desktop-studio.png"
fi
if [ -f "${ROOT_DIR}/assets/zorin-desktop-studio-128.png" ]; then
    install -m 644 "${ROOT_DIR}/assets/zorin-desktop-studio-128.png" "${PKGDIR}/usr/share/icons/hicolor/128x128/apps/zorin-desktop-studio.png"
fi
install -m 644 "${ROOT_DIR}/README.md" "${PKGDIR}/usr/share/doc/${NAME}/README.md"

cat > "${PKGDIR}/usr/bin/${NAME}" << 'EOF'
#!/bin/bash
exec /usr/bin/python3 /usr/lib/zorin-icon-settings/main.py "$@"
EOF
chmod 755 "${PKGDIR}/usr/bin/${NAME}"
install -m 755 "${PKGDIR}/usr/bin/${NAME}" "${PKGDIR}/usr/bin/desktop-studio"

cat > "${PKGDIR}/usr/share/applications/${NAME}.desktop" << EOF
[Desktop Entry]
Name=Zorin Desktop Studio
Name[tr]=Zorin Masaüstü Stüdyo
Comment=Manage Zorin desktop settings, GNOME extensions, power, and diagnostics
Comment[tr]=Zorin masaüstü ayarlarını, GNOME eklentilerini, gücü ve tanılamayı yönet
Exec=${NAME}
Icon=zorin-desktop-studio
Terminal=false
Type=Application
Categories=Settings;DesktopSettings;Utility;
Keywords=zorin;desktop;icons;launcher;gtk;
StartupNotify=true
EOF

cat > "${PKGDIR}/DEBIAN/control" << EOF
Package: ${NAME}
Version: ${VERSION}
Section: utils
Priority: optional
Architecture: ${ARCH}
Depends: python3 (>= 3.10), python3-gi, gir1.2-gtk-3.0, gir1.2-glib-2.0, python3-gi-cairo, libglib2.0-bin
Suggests: sourcedock, systemd, smartmontools, nvme-cli, udisks2
Maintainer: Ali Afacan
Description: Zorin Desktop Studio
 GTK3 desktop and system management center for desktop settings, GNOME
 extensions, power management, permissions, diagnostics, and profiles.
EOF

cat > "${PKGDIR}/DEBIAN/postinst" << 'EOF'
#!/bin/bash
set -e
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -f -t /usr/share/icons/hicolor || true
fi
if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database /usr/share/applications || true
fi
EOF
chmod 755 "${PKGDIR}/DEBIAN/postinst"

find "${PKGDIR}" -type d -exec chmod 755 {} +
find "${PKGDIR}" -type f -exec chmod 644 {} +
chmod 755 "${PKGDIR}/DEBIAN/postinst"
chmod 755 "${PKGDIR}/usr/bin/${NAME}"
chmod 755 "${PKGDIR}/usr/bin/desktop-studio"
chmod 755 "${PKGDIR}/usr/lib/${NAME}/zorin-icon-settings.py"
chmod 755 "${PKGDIR}/usr/lib/${NAME}/zorin-lock-screen-helper"

run_dpkg_deb --build --root-owner-group "${PKGDIR}"
cp "${TMPBUILD}/${PKG}.deb" "${OUTDIR}/${PKG}.deb"
rm -rf "${TMPBUILD}"

echo "==> Output: ${OUTDIR}/${PKG}.deb"
