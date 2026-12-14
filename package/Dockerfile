# Makes the phone's package out of a packed build, see package.py.
# By its digest: the name is given to a newer one every few weeks. For a newer one: docker pull debian:trixie,
# docker image inspect debian:trixie, and the same line in test/Dockerfile.
FROM debian:trixie@sha256:3cda3ca472ce45507a5109c6a3907093e24d9ae67d55954c9a07a45665dafba2
RUN dpkg --add-architecture arm64 && apt-get update -qq && \
    apt-get install -y --no-install-recommends -qq rpm librsvg2-bin binutils gcc-aarch64-linux-gnu libc6-dev-arm64-cross python3 ca-certificates > /dev/null
# What Sailfish lacks: libraries of X and GTK's world, and Python for the relay. A name in the long list that
# cannot be downloaded is one without a package of its own; one of ours that is missing stops the build.
RUN mkdir /debs && cd /debs && \
    P="libatk1.0-0t64 libatk-bridge2.0-0t64 libatspi2.0-0t64 libx11-6 libxcb1 libxext6 libxcomposite1 libxdamage1 libxfixes3 libxrandr2 libgbm1 python3-minimal python3-dbus python3-gi gir1.2-glib-2.0" && \
    L=$(apt-cache depends --recurse --no-recommends --no-suggests --no-conflicts --no-breaks --no-replaces --no-enhances $(for p in $P; do echo $p:arm64; done) | grep -oE '^[a-z0-9.+-]+(:arm64)?$' | sed 's/:arm64$//' | sort -u) && \
    for p in $L; do apt-get download -qq $p:arm64 2> /dev/null || apt-get download -qq $p:all 2> /dev/null || true; done && \
    for p in $P; do ls ${p}_*.deb > /dev/null || exit 1; done && \
    rm -f libc6_*.deb && for f in *.deb; do mkdir -p /root64/$(dpkg-deb -f $f Package) && dpkg-deb -x $f /root64/$(dpkg-deb -f $f Package); done && ls | wc -l
