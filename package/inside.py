"""Runs in the container of package/Dockerfile: lays the package out in /work/root/usr and makes the rpm.

Of Debian's libraries only those go in that the browser or the relay need and that
the phone lacks. phone-libs.txt names the ones that the phone has.
"""

import base64
import os
import re
import shutil
import struct
import subprocess
import sys
from itertools import pairwise
from pathlib import Path

VERSION, RELEASE, DEVICE = sys.argv[1], "1", sys.argv[2]
PACKAGE = f"sharan-browser-{DEVICE}" if DEVICE else "sharan-browser"
HERE, TOP = Path("/repo/package"), Path("/work/root/usr")
APP = TOP / "lib/helium"
PHONE = set((HERE / "phone-libs.txt").read_text().split())
TRIPLE = "aarch64-linux-gnu"
USED = set()  # Debian packages, for their licenses


def run(*command, **more):
    return subprocess.run([str(c) for c in command], check=True, **more)


def needs(path):
    out = run("readelf", "-d", path, capture_output=True, text=True).stdout
    return re.findall(r"\(NEEDED\).*\[(.*)\]", out)


def is_elf(path):
    return path.is_file() and not path.is_symlink() and path.open("rb").read(4) == b"\x7fELF"


def find(name):
    for found in sorted(Path("/root64").glob(f"*/usr/lib/{TRIPLE}/{name}")):
        return found


def closure(path):
    """The libraries that path needs and the phone lacks; None if there is one that nobody has."""
    todo, found = needs(path), {}
    while todo:
        name = todo.pop()
        if name in PHONE or name in found or name.startswith("ld-linux"):
            continue
        if not (lib := find(name)):
            print(f"{path.name}: nobody has {name}")
            return None
        found[name] = lib
        todo += needs(lib)
    return found


def add(source, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(source, dest)
    if str(source).startswith("/root64/"):
        USED.add(source.parts[2])


def rename(pak):
    """Our name in the texts of one language; Helium's services and authors keep theirs. The format is tools/grit's data_pack.py, version 5."""
    data = pak.read_bytes()
    version, encoding, count, _aliases = struct.unpack_from("<IB3xHH", data)
    assert (version, encoding) == (5, 1), pak
    entries = [struct.unpack_from("<HI", data, 12 + 6 * i) for i in range(count + 1)]
    texts = [
        re.sub(rb"\bHelium\b(?! (?:[Ss]ervices|Authors))", b"Sharan Browser", data[a:b])
        for (_, a), (_, b) in pairwise(entries)
    ]
    head, at = bytearray(data[:12]), entries[0][1]
    for (key, _), text in zip(entries, [*texts, b""]):
        head += struct.pack("<HI", key, at)
        at += len(text)
    head += data[12 + 6 * (count + 1) : entries[0][1]]
    pak.write_bytes(head + b"".join(texts))


shutil.copytree("/build", APP)
for language in (APP / "locales").glob("*.pak"):
    rename(language)
assert b"Sharan Browser" in (APP / "locales/en-US.pak").read_bytes()
shutil.copy("/icon.png", APP / "product_logo_256.png")
shutil.copy(HERE / "fonts.conf", APP / "fonts.conf")
(APP / "helium.sh").write_text((HERE / "helium.sh").read_text().replace("@VERSION@", VERSION))
(APP / "helium.sh").chmod(0o755)
libs = {}
for binary in [p for p in APP.rglob("*") if is_elf(p)]:
    found = closure(binary)
    if found is None:
        sys.exit(f"{binary} cannot run")
    libs |= found

# Python: Debian's, without the modules whose libraries the phone lacks.
python = APP / "python"
PACKAGES = (
    "libpython3.13-minimal",
    "libpython3.13-stdlib",
    "python3.13-minimal",
    "python3-dbus",
    "python3-gi",
    "gir1.2-glib-2.0",
    "libgirepository-1.0-1",
)
KEEP_LIBS = re.compile(r"_(dbus|gi)\w*\.|_gi|_dbus")
SKIP = {
    "ensurepip",
    "idlelib",
    "pydoc_data",
    "tkinter",
    "turtledemo",
    "venv",
    "test",
    "__pycache__",
    "_pyrepl",
    "curses",
    "dbm",
    "sqlite3",
    "wsgiref",
}
UNUSED = re.compile(r"_test|_xxtest|_ctypes_test|xx|_codecs_|_curses|_sqlite3|_ssl")
for package in PACKAGES:
    root = Path("/root64") / package
    assert root.is_dir(), f"{package} was not downloaded: see package/Dockerfile"
    for source in sorted(root.rglob("*")):
        name = source.relative_to(root)
        if not source.is_file() or SKIP & set(name.parts) or UNUSED.match(name.name):
            continue
        if name.parts[:3] in (("usr", "lib", "python3.13"), ("usr", "lib", "python3")):
            dest = python / (
                Path("lib") / Path(*name.parts[2:]) if name.parts[2] == "python3.13" else Path(*name.parts[3:])
            )
        elif name.suffix == ".typelib":
            dest = python / "girepository-1.0" / name.name
        else:
            continue
        if is_elf(source):
            found = closure(source)
            if found is None or (found and not KEEP_LIBS.search(source.name)):
                print("left out:", source.name, *(found or ()))
                continue
            libs |= found
        add(source, dest)
interpreter = Path("/root64/python3.13-minimal/usr/bin/python3.13")
libs |= closure(interpreter)
add(interpreter, python / "bin/python3")
# Compiled here: the folder belongs to root on the phone.
run(
    "python3",
    "-m",
    "compileall",
    "-q",
    "--invalidation-mode",
    "unchecked-hash",
    "-s",
    python,
    "-p",
    "/usr/lib/helium/python",
    python,
)

for name, lib in libs.items():
    add(lib.resolve(), APP / "lib" / name)
print("from Debian:", *sorted(libs))

for name in ("wl-relais.py", "maliit_pont.py", "LICENSE"):
    add(Path("/relay") / name, APP / "relay" / name)
licenses = APP / "licenses"
for package in sorted(USED):
    for text in (Path("/root64") / package / "usr/share/doc").glob("*/copyright"):
        add(text, licenses / f"debian-{package}")
add(Path("/repo/LICENSE"), licenses / "GPL-3.0")
# Which version of each: so that one with a known fault can be found in a package that is out.
versions = dict(
    run("dpkg-deb", "-W", deb, capture_output=True, text=True).stdout.split() for deb in Path("/debs").glob("*.deb")
)
(licenses / "debian-packages.txt").write_text("".join(f"{name} {versions[name]}\n" for name in sorted(USED)))

(TOP / "bin").mkdir()
run("aarch64-linux-gnu-gcc", "-Os", "-s", "-Wall", "-Wextra", "-Werror", "-o", TOP / "bin/helium", HERE / "helium.c")
add(HERE / "xdg-open", APP / "bin/xdg-open")
add(HERE / "sharan-browser.desktop", TOP / "share/applications/sharan-browser.desktop")
add(HERE / "sharan-browser.profile", TOP.parent / "etc/sailjail/permissions/sharan-browser.profile")
Path("/work/icon.svg").write_text(
    '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 256 256"><image width="256" height="256" xlink:href="data:image/png;base64,'
    + base64.b64encode(Path("/icon.png").read_bytes()).decode()
    + '"/></svg>'
)
for size in (86, 108, 128, 172, 256):
    icon = TOP / f"share/icons/hicolor/{size}x{size}/apps/sharan-browser.png"
    icon.parent.mkdir(parents=True)
    run("rsvg-convert", "-w", size, "-h", size, "-o", icon, "/work/icon.svg")
for path in TOP.parent.rglob("*"):
    if not path.is_symlink():
        path.chmod(0o755 if path.is_dir() or os.access(path, os.X_OK) else 0o644)

run(
    "tar",
    "--owner=0",
    "--group=0",
    "-C",
    TOP / "lib",
    "-czf",
    f"/out/{PACKAGE}-{VERSION}-{RELEASE}.aarch64.tar.gz",
    "helium",
)
# The phone's own libraries, by name: rpm refuses instead of installing a browser that cannot start.
used = {n for p in APP.rglob("*") if is_elf(p) for n in needs(p)} & PHONE
print("from the phone:", *sorted(used))
needed = sorted(
    {n for p in APP.rglob("*") if is_elf(p) for n in needs(p)} - set(libs) - {p.name for p in APP.iterdir()}
)
requires = "".join(f"Requires: {n}()(64bit)\n" for n in needed if not n.startswith("ld-linux"))
spec = (
    (HERE / "helium.spec")
    .read_text()
    .replace("%{requires}", requires)
    .replace("%{version_}", VERSION)
    .replace("%{release_}", RELEASE)
)
# A device's own package stands in for sharan-browser, and the two are never installed together: installing it
# replaces sharan-browser in the same step (Obsoletes), the way sharan-browser replaced helium. Never the other way
# round: on a phone with both sources, sharan-browser would then replace the device's package at the next update.
if DEVICE:
    spec = spec.replace(
        "Name:       sharan-browser\n",
        f"Name:       {PACKAGE}\nProvides:   sharan-browser = {VERSION}-{RELEASE}\nConflicts:  sharan-browser\n"
        "Obsoletes:  sharan-browser\n",
    )
    assert PACKAGE in spec
Path("/work/helium.spec").write_text(spec)
run(
    "rpmbuild",
    "-bb",
    "--quiet",
    "--target",
    "aarch64",
    "--define",
    "_topdir /work/rpm",
    "--define",
    "_rpmdir /out",
    "--define",
    "_build_name_fmt %{NAME}-%{VERSION}-%{RELEASE}.%{ARCH}.rpm",
    "--define",
    "_buildhost localhost",
    "--define",
    "_dbpath /work/rpmdb",
    "/work/helium.spec",
)
