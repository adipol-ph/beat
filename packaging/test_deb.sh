#!/bin/sh
# Installs BEAT, tries it and removes it again. Run it as root, and only in a throwaway
# system such as a container:  test_deb.sh beat-pulsar_2.0.0_amd64.deb picture.png
set -eu
deb=$(realpath "$1")
picture=$2

step() { echo "=== $*"; }

step "Install"
apt-get install -y -o APT::Sandbox::User=root "$deb"
dpkg --status beat-pulsar | grep "^Status: install ok installed"
test -f /usr/share/applications/beat-pulsar.desktop
test -f /usr/lib/udev/rules.d/70-beat-pulsar.rules

step "Every library is there"   # BEAT looks in its own folder first
missing=$(find /opt/beat-pulsar -name "*.so*" -type f \
          -exec env LD_LIBRARY_PATH=/opt/beat-pulsar/_internal ldd {} + 2>/dev/null | grep "not found" | sort -u || true)
test -z "$missing" || { echo "$missing"; exit 1; }

step "Start it as the app menu does, and find the simulated pulsar"
command=$(sed -n "s/^Exec=//p" /usr/share/applications/beat-pulsar.desktop)
$command --version
$command --self-test "$picture"
test -s "$picture"

step "Remove"
apt-get purge -y -o APT::Sandbox::User=root beat-pulsar
for left in /opt/beat-pulsar /usr/bin/beat /usr/share/applications/beat-pulsar.desktop \
            /usr/lib/udev/rules.d/70-beat-pulsar.rules; do
    test ! -e "$left" || { echo "left behind: $left"; exit 1; }
done
step "Everything worked"
