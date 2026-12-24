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
problems=
problem() { echo "PROBLEM: $*"; problems="$problems $*."; }   # go on, but fail at the end
wait_for() {   # wait_for SECONDS COMMAND...
    local end=$((SECONDS + $1)); shift
    until "$@" >/dev/null 2>&1; do [ $SECONDS -lt $end ] || return 1; sleep 1; done
}
is_running() { pgrep -f "^$program"; }
is_gone() { ! is_running; }
limited() { perl -e 'alarm shift; exec @ARGV' "$@"; }   # limited SECONDS COMMAND...
windows() {   # the programs that have a window on the screen
    osascript -l JavaScript -e 'ObjC.import("CoreGraphics")
        ObjC.deepUnwrap(ObjC.castRefToObject($.CGWindowListCopyWindowInfo(1, 0)))
            .filter(w => w.kCGWindowLayer === 0).map(w => w.kCGWindowOwnerName).join("\n")'
}
shows_window() { windows | grep -x BEAT; }
ask_for_icon() {   # Qt asks for the same one, and waits for it before it shows the first window
    local result=0
    limited 30 osascript -l JavaScript -e 'ObjC.import("AppKit")
        const icon = $.NSWorkspace.sharedWorkspace.iconForFileType("com.apple.application-bundle")
        "  got an icon of " + icon.TIFFRepresentation.length + " bytes"' || result=$?
    test $result != 142 || { echo "  no answer in 30 seconds"; return 1; }
}
sample_icon_service() {   # sample_icon_service NAME
    local pid
    for pid in $(pgrep iconservices); do
        sudo sample "$pid" 2 -file "$pictures/$1-icon-service-$pid.txt" >/dev/null 2>&1 || true
    done
}
explain() {   # explain NAME: save what BEAT is busy with
    local pid; pid=$(is_running | head -1)
    ps -o pid,stat,etime,time,command -p "$pid" || true
    sudo sample "$pid" 3 -file "$pictures/$1-sample.txt" >/dev/null 2>&1 || true
    log show --last 3m --style compact --predicate 'process == "BEAT" OR eventMessage CONTAINS "BEAT"' \
        2>&1 | tail -300 > "$pictures/$1-log.txt" || true
    sample_icon_service "$1"
}
finder_copy() {   # finder_copy FILE FOLDER
    osascript - "$1" "$2" <<'END'
on run {theFile, theFolder}
    with timeout of 90 seconds
        tell application "Finder" to duplicate (POSIX file theFile as alias) to (POSIX file theFolder as alias)
    end timeout
end run
END
}

step "Can this Mac draw icons?"   # before it has seen anything of BEAT
icons=yes
if ! ask_for_icon; then
    sample_icon_service before-beat
    sudo killall -9 iconservicesagent iconservicesd || true
    sleep 5
    ask_for_icon || ask_for_icon || icons=
fi

step "Open the disk image"
open "$image"
wait_for 60 test -d /Volumes/BEAT/BEAT.app || fail "the disk image does not open"
test "$(readlink /Volumes/BEAT/Applications)" = /Applications || fail "no Applications folder"
sleep 4
screencapture -x "$pictures/1-disk-image.png"

step "Copy BEAT to Applications with Finder"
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
    if try "$trial/Tiny.app" /Applications && ! try /Volumes/BEAT/BEAT.app /Applications; then
        problem "Finder copies other apps, but not BEAT"
    fi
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

if test -z "$icons"; then
    # GitHub's Intel Macs with macOS 26 are like this. Shown on the page of the run:
    echo "::warning title=BEAT was not opened on macOS $(sw_vers -productVersion), $(uname -m)::This" \
        "test Mac does not answer when an app asks for an icon, so no app made with Qt can show" \
        "its window here. BEAT was only installed, checked and removed."
    rm -rf "$app"
    exit 0
fi

step "Open it like any other app"
open "$app"
wait_for 60 is_running || fail "BEAT does not start"
if ! wait_for 60 shows_window; then
    problem "BEAT does not show its window"
    echo "Windows on the screen: $(windows 2>&1)"
    screencapture -x "$pictures/no-window.png" || true
    explain no-window
    pkill -9 -f "^$program" || true
    wait_for 20 is_gone || true
    open "$app"
    if wait_for 60 shows_window; then echo "  but it does the second time"; else explain no-window-again; fi
fi
sleep 5
is_running >/dev/null || fail "BEAT stopped by itself"
screencapture -x "$pictures/2-beat.png"
osascript -e 'with timeout of 20 seconds
    tell application "BEAT" to quit
end timeout' || true   # Qt answers "canceled" and then quits
if ! wait_for 20 is_gone; then
    problem "BEAT does not quit"
    explain no-quit
    pkill -9 -f "^$program" || true
fi

step "Find the simulated pulsar, in English and on a Thai Mac"
limited 120 "$program" --self-test "$pictures/self-test.png" || problem "the simulated pulsar was not found"
# Thai as in System Settings, and BEAT started as Finder does it, not from this shell.
defaults write -g AppleLanguages -array th-TH en-TH
defaults write -g AppleLocale th_TH
echo "From this shell: $(limited 120 "$program" --self-test "$pictures/thai-shell.png")"
echo "The same without LANG: $(limited 120 env -u LANG -u LC_ALL -u LC_CTYPE \
    "$program" --self-test "$pictures/thai-no-lang.png")"
limited 120 open -W -n --stdout "$pictures/thai.txt" "$app" --args --self-test "$pictures/self-test-thai.png" || true
echo "Like Finder: $(cat "$pictures/thai.txt")"
grep -q "found, language th" "$pictures/thai.txt" || problem "it does not start in Thai on a Thai Mac"
defaults write -g AppleLanguages -array en-US
defaults write -g AppleLocale en_US

step "What people see the first time after downloading it"   # to look at, not a test
xattr -w com.apple.quarantine "0081;$(printf %x "$(date +%s)");Safari;" "$app"
spctl --assess --type execute --verbose=2 "$app" || true
open "$app" & sleep 8
screencapture -x "$pictures/3-first-time.png"
pkill -f "^$program" || true

step "Remove it"
rm -rf "$app"
test ! -e "$app" || fail "it cannot be removed"
test -z "$problems" || fail "$problems"
step "Everything worked"
