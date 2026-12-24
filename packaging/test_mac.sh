#!/bin/bash
# Installs BEAT the way a person would (open the disk image, copy the app to Applications),
# tries it and removes it again. Saves pictures. Only for a throwaway Mac.
#     test_mac.sh BEAT-2.1.0-mac-apple.dmg folder-for-pictures
set -eu
image=$1
pictures=$2
app=/Applications/BEAT.app
program=$app/Contents/MacOS/BEAT
mkdir -p "$pictures"
pictures=$(cd "$pictures" && pwd)

step() { echo "=== $*"; }
fail() { echo "FAILED: $*"; screencapture -x "$pictures/failed.png" || true; exit 1; }
wait_for() {   # wait_for SECONDS COMMAND...
    local end=$((SECONDS + $1)); shift
    until "$@" >/dev/null 2>&1; do [ $SECONDS -lt $end ] || return 1; sleep 1; done
}
is_running() { pgrep -f "^$program"; }
is_gone() { ! is_running; }
finder_copy() {   # finder_copy FILE FOLDER
    osascript - "$1" "$2" <<'END'
on run {theFile, theFolder}
    with timeout of 90 seconds
        tell application "Finder" to duplicate (POSIX file theFile as alias) to (POSIX file theFolder as alias)
    end timeout
end run
END
}

step "Open the disk image"
open "$image"
wait_for 60 test -d /Volumes/BEAT/BEAT.app || fail "the disk image does not open"
test "$(readlink /Volumes/BEAT/Applications)" = /Applications || fail "no Applications folder"
sleep 4
screencapture -x "$pictures/1-disk-image.png"

step "Copy BEAT to Applications with Finder"
beat_at_fault=
if ! finder_copy /Volumes/BEAT/BEAT.app /Applications; then
    screencapture -x "$pictures/finder-problem.png" || true
    # Is it BEAT, or can Finder not copy anything on this test machine?
    trial=$(mktemp -d)
    osacompile -o "$trial/Tiny.app" -e beep
    echo hello > "$trial/tiny.txt"
    ls -ld /Applications
    try() { if finder_copy "$1" "$2"; then echo "  copied: $1 to $2"; else echo "  not copied: $1 to $2"; return 1; fi; }
    try "$trial/tiny.txt" /Applications || true
    try "$trial/tiny.txt" "$HOME/Desktop" || true
    try /Volumes/BEAT/BEAT.app "$HOME/Desktop" || true
    if try "$trial/Tiny.app" /Applications; then beat_at_fault=yes; fi
    if try /Volumes/BEAT/BEAT.app /Applications; then beat_at_fault=; fi   # only a hiccup
    rm -rf "$trial" /Applications/Tiny.app /Applications/tiny.txt "$HOME/Desktop/tiny.txt" "$HOME/Desktop/BEAT.app"
    # Copy it another way, so that the rest is tried in any case.
    test -d "$app" || { echo "NOTE: copied without Finder"; ditto /Volumes/BEAT/BEAT.app "$app"; }
fi
test -x "$program" || fail "the app is not in Applications"
hdiutil detach /Volumes/BEAT -quiet || hdiutil detach /Volumes/BEAT -force

step "Signature, kind of chip and version"
codesign --verify --deep --strict "$app" || fail "the signature is wrong"
lipo -archs "$program" | grep -w "$(uname -m)" || fail "it is for the other kind of chip"
"$program" --version
defaults read "$app/Contents/Info.plist" LSMinimumSystemVersion

step "Open it like any other app"
open "$app"
wait_for 60 is_running || fail "BEAT does not start"
sleep 8
is_running >/dev/null || fail "BEAT stopped by itself"
screencapture -x "$pictures/2-beat.png"
osascript -e 'tell application "BEAT" to quit' || true
wait_for 20 is_gone || fail "BEAT does not quit"

step "Find the simulated pulsar, in English and on a Thai Mac"
"$program" --self-test "$pictures/self-test.png" || fail "the simulated pulsar was not found"
defaults write io.github.adipol-ph.beat AppleLocale th_TH
defaults write io.github.adipol-ph.beat AppleLanguages -array th-TH en-TH
result=$("$program" --self-test "$pictures/self-test-thai.png") || fail "it does not work in Thai"
echo "$result"
defaults delete io.github.adipol-ph.beat
case $result in *"language th"*) ;; *) fail "it does not start in Thai on a Thai Mac";; esac

step "What people see the first time after downloading it"   # to look at, not a test
xattr -w com.apple.quarantine "0081;$(printf %x "$(date +%s)");Safari;" "$app"
spctl --assess --type execute --verbose=2 "$app" || true
open "$app" & sleep 8
screencapture -x "$pictures/3-first-time.png"
pkill -f "^$program" || true

step "Remove it"
rm -rf "$app"
test ! -e "$app" || fail "it cannot be removed"
test -z "$beat_at_fault" || fail "Finder copies other apps, but not BEAT"
step "Everything worked"
