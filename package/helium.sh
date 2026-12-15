#!/bin/sh
# Starts Helium on the phone: helium [address] [Helium's own arguments]
# Installed (/usr/bin/helium) its data are in ~/.local/share/helium, in an
# unpacked folder in that folder. A second start passes the address on.
# Everything that a flag can do is here; patches/ holds what a flag cannot do.
unset ENV BASH_ENV EGL_DRIVER
HERE=$(dirname "$(readlink -f "$0")")
# An unpacked copy has a name of its own, so that the home screen never takes it for the installed browser.
case $HERE in
    /usr/*) DATA=$HOME/.local/share/helium NAME=/usr/bin/helium ;;
    *) DATA=$HERE/data NAME=$HERE/helium.sh ;;
esac
mkdir -p "$DATA" && chmod 700 "$DATA" || exit 1
# No question about sending crash reports: they would go to the makers of another build. It can be turned on in the settings.
[ -e "$DATA/profile/Local State" ] || { mkdir -p "$DATA/profile" && echo '{"helium":{"crash_reporting":{"mode":0}}}' > "$DATA/profile/Local State"; }
export XDG_RUNTIME_DIR=${XDG_RUNTIME_DIR:-/run/user/$(id -u)} CHROME_DESKTOP=sharan-browser.desktop EGL_PLATFORM=wayland
export DBUS_SESSION_BUS_ADDRESS=${DBUS_SESSION_BUS_ADDRESS:-unix:path=$XDG_RUNTIME_DIR/dbus/user_bus_socket}
# Here and not in the runtime directory: each start has a jail of its own, and these files are in all of them.
SOCKET=$DATA/wayland

# The whole height, beside the notch too, only when the home screen gives it to
# programs with this line in their .desktop file. It finds the installed
# sharan-browser.desktop by the name of the relay. Sharan Home says it with SHARAN_FULL_SCREEN.
UI=--phone-ui
[ $NAME = /usr/bin/helium ] && [ -e /usr/share/applications/sharan-browser.desktop ] && UI=--phone-ui=full
[ -n "$SHARAN_FULL_SCREEN" ] || grep -qs X-Sharan-Full-Screen /usr/share/lipstick-jolla-home-qt5/windowwrappers/XdgWindowWrapper.qml || UI=--phone-ui

# GPU: the driver works only inside the main process (no GBM, no dmabuf here).
# --disable-gpu-vsync: otherwise a swap waits for a frame callback that Jolla's
# compositor does not send to a hidden window, and the browser freezes.
# --touch-slop-distance: the browser takes twice the value, because the
# compositor does not tell how wide the touch is. A page starts to move after
# 10 units, as on an iPhone.
# PermissionsKillSwitch: websites get a no for the location, notifications and
# the camera without a question. The package has no way to them yet (see
# Permissions in sharan-browser.desktop); the switch is Chromium's own for a
# permission that must be off. The microphone works.
# WebGPUService off: the graphics driver runs inside the main process here,
# and websites do without WebGPU.
browser() {
    FONTCONFIG_FILE=$HERE/fonts.conf LD_LIBRARY_PATH=$HERE/lib WAYLAND_DISPLAY=$SOCKET PATH=$HERE/bin:$PATH exec "$HERE/helium" \
        --ozone-platform=wayland --enable-wayland-ime --wayland-text-input-version=3 \
        --in-process-gpu --use-gl=angle --use-angle=gles --ignore-gpu-blocklist --disable-gpu-vsync \
        --force-device-scale-factor=2.5 --touch-events=enabled --top-chrome-touch-ui=enabled \
        --enable-viewport --use-mobile-user-agent --enable-features=OverlayScrollbar:mode/overlay,ResampleScrollEventsForFling,UpdateScrollPredictorInputMapping,ScrollPredictorRefinedHasPrediction --touch-slop-distance=5 $UI --phone-package=@VERSION@ \
        --disable-features=WebGPUService --force-fieldtrials=PermissionsKillSwitch/Blocked \
        --force-fieldtrial-params=PermissionsKillSwitch.Blocked:Geolocation/blocked/Notifications/blocked/VideoCapture/blocked \
        --no-first-run --no-default-browser-check --password-store=basic --user-data-dir="$DATA/profile" "$@" < /dev/null
}

# One start at a time holds the lock for as long as the browser runs.
exec 9> "$DATA/lock"
# The browser raises its window for an address; without one the home screen does.
# A second start: the browser that runs, or is about to, gets the address.
pass() {
    i=0; while [ ! -L "$DATA/profile/SingletonLock" ] && [ $i -lt 100 ]; do i=$((i+1)); sleep .1; done
    (browser "$@") >> "$DATA/helium.log" 2>&1
}
if ! flock -n 9; then
    exec 9>&-
    [ $# -gt 0 ] && pass "$@"
    exit 0
fi

# The relay (of obsidian-sailfish, MPL-2.0) gives the browser what Jolla's
# compositor lacks: keyboard, popups, wl_compositor 4. The home screen knows
# the window by the name of the relay.
rm -f "$SOCKET"
# Ours is the only start now: a lock that is still there is left from an end without a goodbye, and pass() waits for the new one.
rm -f "$DATA/profile/SingletonLock"
# The log of the time before stays: it says when the home screen went away.
[ -e "$DATA/relay.log" ] && mv -f "$DATA/relay.log" "$DATA/relay.old.log"
(LD_LIBRARY_PATH=$HERE/lib PYTHONHOME=$HERE/python PYTHONPATH=$HERE/python/dist-packages \
    GI_TYPELIB_PATH=$HERE/python/girepository-1.0 \
    exec -a "$NAME" "$HERE/python/bin/python3" "$HERE/relay/wl-relais.py" "$SOCKET" /run/display/wayland-0 \
    > "$DATA/relay.log" 2>&1 < /dev/null 9>&-) &
RELAY=$!
i=0; while [ ! -S "$SOCKET" ] && [ $i -lt 50 ]; do i=$((i+1)); sleep .1; done

# The phone's graphics driver ends a program whose command line is longer than 1 KB ("FORTIFY: vsprintf: prevented
# a write into a 1023-byte buffer"), and the line above takes 860 bytes of it. So a long address comes with a
# second start, which passes it on before the driver is loaded, and the browser starts with its own arguments only.
LONG=; for a; do case $a in -*) ;; *) [ ${#a} -gt 100 ] && LONG=1 ;; esac; done
if [ -n "$LONG" ]; then
    (for a; do shift; case $a in -*) set -- "$@" "$a" ;; esac; done; browser "$@") > "$DATA/helium.log" 2>&1 9>&- &
    BROWSER=$!
    pass "$@" 9>&- &
else
    (browser "$@") > "$DATA/helium.log" 2>&1 9>&- &
    BROWSER=$!
fi
trap 'kill $BROWSER' TERM INT HUP
wait $BROWSER; RESULT=$?
kill -0 $BROWSER 2> /dev/null && wait $BROWSER  # a signal ends the first wait
# A restart (Protected Video asks for one) starts the next browser as this one ends, and the profile says so. The
# relay stays while that one runs: it takes the lock in the profile within a few seconds.
while grep -qs '"was":{"restarted":true' "$DATA/profile/Local State"; do
    i=0; NEXT=
    while [ $i -lt 100 ]; do
        NEXT=$(readlink "$DATA/profile/SingletonLock"); NEXT=${NEXT##*-}
        [ -n "$NEXT" ] && [ "$NEXT" != "$BROWSER" ] && kill -0 "$NEXT" 2> /dev/null && break
        NEXT=; i=$((i+1)); sleep .1
    done
    [ -n "$NEXT" ] || break
    BROWSER=$NEXT  # for the trap too
    while kill -0 $BROWSER 2> /dev/null; do sleep 1; done
done
kill $RELAY 2> /dev/null
exit $RESULT
