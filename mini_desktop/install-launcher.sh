#!/bin/sh
set -eu

project=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
application_dir=${XDG_DATA_HOME:-"$HOME/.local/share"}/applications
desktop_dir=$(xdg-user-dir DESKTOP)
name=org.mixu.cyberlinkmini.desktop

test -x "$project/mini_desktop/launch.sh"
test -f "$project/resources/CYBER-INTRO-GOLD/reference/assets/icons/mixu-cyberlink-512.png"
mkdir -p "$application_dir"
entry=$(mktemp "$application_dir/.mixu-mini.XXXXXXXX.desktop")
trap 'rm -f -- "$entry"' EXIT

cat > "$entry" <<EOF
[Desktop Entry]
Type=Application
Name=MIXU CYBERLINK MINI V1.0 PROFESSIONAL
Comment=Local hardware and system telemetry
Comment[de]=Lokale Hardware- und Systemtelemetrie
Comment[pl]=Lokalna telemetria sprzętu i systemu
Exec="$project/mini_desktop/launch.sh"
TryExec=$project/mini_desktop/launch.sh
Path=$project
Icon=$project/resources/CYBER-INTRO-GOLD/reference/assets/icons/mixu-cyberlink-512.png
Terminal=false
Categories=Utility;
StartupNotify=true
EOF

desktop-file-validate "$entry"
install -m 644 "$entry" "$application_dir/$name"
if [ "$desktop_dir" != "$HOME" ] && [ -d "$desktop_dir" ]; then
    install -m 755 "$entry" "$desktop_dir/$name"
fi
if command -v kbuildsycoca6 >/dev/null 2>&1; then
    kbuildsycoca6
fi
printf '%s\n' "$application_dir/$name"
