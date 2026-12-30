#!/bin/sh
set -eu
cd "$(dirname "$0")"
base=$PWD
out=${1:-"$base/dist/Aktar.deb"}
case "$out" in /*) ;; *) out="$base/$out";; esac
mkdir -p "$(dirname "$out")"
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT HUP INT TERM
mkdir -p "$stage/DEBIAN" "$stage/usr/bin" "$stage/usr/lib/aktar" "$stage/usr/share/applications" "$stage/usr/share/metainfo" "$stage/usr/share/icons/hicolor/scalable/apps" "$stage/usr/share/icons/hicolor/256x256/apps" "$stage/usr/share/doc/aktar-etap"
install -m644 packaging/control "$stage/DEBIAN/control"
install -m755 packaging/aktar "$stage/usr/bin/aktar"
install -m644 src/*.py src/web.html src/web.css src/web.js "$stage/usr/lib/aktar/"
install -m644 assets/aktar.png "$stage/usr/lib/aktar/aktar.png"
install -m644 packaging/*.desktop "$stage/usr/share/applications/"
install -m644 packaging/*.metainfo.xml "$stage/usr/share/metainfo/"
install -m644 assets/aktar.svg "$stage/usr/share/icons/hicolor/scalable/apps/"
install -m644 assets/aktar.png "$stage/usr/share/icons/hicolor/256x256/apps/"
install -m644 docs/README.md LICENSE "$stage/usr/share/doc/aktar-etap/"
install -m644 packaging/copyright "$stage/usr/share/doc/aktar-etap/"
printf 'Installed-Size: %s\n' "$(du -sk "$stage/usr" | cut -f1)" >> "$stage/DEBIAN/control"
(cd "$stage"; find usr -type f -print0 | sort -z | xargs -0 md5sum > DEBIAN/md5sums)
dpkg-deb --root-owner-group -b "$stage" "$out"
