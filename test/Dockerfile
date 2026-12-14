# An x86_64 Debian that can run the arm64 browser (qemu) in a window nobody sees (weston or sway).
# For test/emulated.py and test/phone_window.py
# The same one as in package/Dockerfile.
FROM debian:trixie@sha256:3cda3ca472ce45507a5109c6a3907093e24d9ae67d55954c9a07a45665dafba2
RUN dpkg --add-architecture arm64 && apt-get update && apt-get install -y --no-install-recommends \
    qemu-user-static weston sway grim wlrctl wtype dbus-daemon dconf-cli dconf-service busybox python3 python3-websocket fonts-dejavu-core ca-certificates \
    libc6:arm64 libstdc++6:arm64 libnss3:arm64 libgtk-3-0t64:arm64 libasound2t64:arm64 libgbm1:arm64 libxkbcommon0:arm64 libatk-bridge2.0-0t64:arm64 libdrm2:arm64 libxcomposite1:arm64 libxdamage1:arm64 libxrandr2:arm64 libegl1:arm64 libgles2:arm64
