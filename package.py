"""uv run --no-project package.py NAME VERSION [DEVICE]: the installable package of the packed build dist/NAME.

VERSION is the package's own, like 0.1.12; each one that was given to anybody is used once.
The build has to be checked first: test/release.py NAME.
Writes dist/rpm/sharan-browser-VERSION-1.aarch64.rpm and the same files as .tar.gz, which run from any folder.
With DEVICE (ssu's device model, like miami) the package is sharan-browser-DEVICE: for the package source of that
device only. It takes the place of sharan-browser, which the other packages ask for.
"""

import hashlib
import io
import os
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
IMAGE = "helium-jolla-package"
RELAY = "https://github.com/solboki/obsidian-sailfish/archive/refs/tags/v0.3.0.tar.gz"
RELAY_SHA256 = "30545dcafc9a772d6daadc817d78b0bf8e56b9a3a816984796f1ed437e996dc8"


def main(name, version, device=""):
    package = f"sharan-browser-{device}" if device else "sharan-browser"
    # The relay with our patch, under the patch's own number: a changed patch is never left out.
    patch = hashlib.sha256((ROOT / "package/relay.patch").read_bytes()).hexdigest()[:8]
    out, relay = ROOT / "dist/rpm", ROOT / f"dist/relay-0.3.0-{patch}"
    out.mkdir(exist_ok=True)
    if (out / f"{package}-{version}-1.aarch64.rpm").exists():
        sys.exit("this version exists: take the next number")
    if not (ROOT / f"dist/{name}.checked").exists():
        sys.exit(f"dist/{name} is not checked: uv run --no-project test/release.py {name}")
    if not relay.exists():
        data = urllib.request.urlopen(RELAY).read()
        assert hashlib.sha256(data).hexdigest() == RELAY_SHA256
        relay.mkdir()
        with tarfile.open(fileobj=io.BytesIO(data)) as tar:
            for file in ("wl-relais.py", "maliit_pont.py", "LICENSE"):
                (relay / file).write_bytes(tar.extractfile(f"obsidian-sailfish-0.3.0/{file}").read())
        subprocess.run(["patch", "-p1", "-d", relay, "-i", ROOT / "package/relay.patch"], check=True)
    # Without the cache: each package gets Debian's libraries as they are today, with their fixes.
    subprocess.run(["docker", "build", "-q", "--no-cache", "-t", IMAGE, ROOT / "package"], check=True)
    subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "--cpus",
            "6",
            "-e",
            "HOME=/work",
            "--tmpfs",
            f"/work:exec,uid={os.getuid()},gid={os.getgid()}",
            "-u",
            f"{os.getuid()}:{os.getgid()}",
            "-v",
            f"{ROOT / 'package'}:/repo/package:ro",
            "-v",
            f"{ROOT / 'LICENSE'}:/repo/LICENSE:ro",
            "-v",
            f"{ROOT / 'dist' / name}:/build:ro",
            "-v",
            f"{relay}:/relay:ro",
            "-v",
            f"{ROOT / 'docs/icon.png'}:/icon.png:ro",
            "-v",
            f"{out}:/out",
            IMAGE,
            "python3",
            "-I",
            "/repo/package/inside.py",
            version,
            device,
        ],
        check=True,
    )
    made = f"{package}-{version}-1.aarch64"
    print(f"dist/rpm/{made}.rpm\ndist/rpm/{made}.tar.gz   uv run --no-project test/package.py dist/rpm/{made}.tar.gz")


main(*sys.argv[1:]) if len(sys.argv) in (3, 4) else sys.exit(__doc__)
