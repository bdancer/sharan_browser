"""Starts the installed package as the phone does: uv run --no-project test/package.py PACKAGE.tar.gz

Launcher, relay, the relay's own Python, a page, a second start with an address, the end. Emulated, so
neither the phone's graphics driver nor its compositor (sway plays it) is part of this.
"""

import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import emulated
from emulated import wait


def inside():
    import threading
    from http.server import ThreadingHTTPServer

    threading.Thread(target=ThreadingHTTPServer(("127.0.0.1", 8000), emulated.Pages).serve_forever, daemon=True).start()
    run = Path("/tmp/run")
    run.mkdir(mode=0o700)
    subprocess.run("mount -t tmpfs none /run && mkdir /run/display /run/lock", shell=True, check=True)
    os.environ.update(
        XDG_RUNTIME_DIR=str(run),
        HOME="/tmp/home",
        WLR_BACKENDS="headless",
        WLR_RENDERER="pixman",
        WLR_LIBINPUT_NO_DEVICES="1",
        DBUS_SESSION_BUS_ADDRESS="unix:path=/tmp/run/bus",
    )
    Path("/tmp/home").mkdir()
    subprocess.Popen(
        ["dbus-daemon", "--session", "--nofork", "--address=unix:path=/tmp/run/bus"], stderr=subprocess.DEVNULL
    )
    Path("/tmp/sway").write_text(
        "output HEADLESS-1 mode 1032x2272 scale 1\nseat * hide_cursor 300\ndefault_border none\nxwayland disable\n"
    )
    log = open("/tmp/sway.log", "w")  # noqa: SIM115    until the end
    subprocess.Popen(["sway", "-c", "/tmp/sway"], stdout=log, stderr=subprocess.STDOUT)
    socket = wait(lambda: next(run.glob("wayland-?"), None), 20)
    Path("/run/display/wayland-0").symlink_to(socket)
    app = Path("/opt/helium")
    command = [
        "busybox",
        "sh",
        app / "helium.sh",
        "--no-sandbox",
        "--no-zygote",
        "--disable-gpu",
        "--test-type",
        "--remote-debugging-port=9333",
        "--remote-allow-origins=*",
    ]
    first = subprocess.Popen([*command, "http://127.0.0.1:8000/tag"])
    Path("/tmp/helium.log").symlink_to(app / "data/helium.log")  # what wait() shows
    urls = lambda: [
        t["url"]
        for t in json.load(urllib.request.urlopen("http://127.0.0.1:9333/json", timeout=5))
        if t["type"] == "page"
    ]
    wait(lambda: any("/tag" in u for u in urls()))
    print("page open", flush=True)
    relay = (app / "data/relay.log").read_text()
    print("relay says:", relay or "nothing")
    assert "Traceback" not in relay and "indisponible : ModuleNotFoundError" not in relay and "ImportError" not in relay
    names = [
        p.read_bytes().split(b"\0")[:3] for p in Path("/proc").glob("[0-9]*/cmdline") if b"wl-relais" in p.read_bytes()
    ]
    print("relay runs as", names, flush=True)
    time.sleep(10)
    subprocess.run(["grim", "/out/package.png"], check=True, env=os.environ | {"WAYLAND_DISPLAY": socket.name})
    second = subprocess.run(
        [
            "busybox",
            "sh",
            app / "helium.sh",
            "--no-sandbox",
            "--no-zygote",
            "--disable-gpu",
            "http://127.0.0.1:8000/second-tag",
        ],
        check=False,
        timeout=200,
    )
    wait(lambda: any("second" in u for u in urls()), 60)
    print("second start passed its address on", second.returncode, flush=True)
    assert (
        subprocess.run(["busybox", "sh", app / "helium.sh"], check=False, timeout=20).returncode == 0
    )  # no address: only to the front
    first.terminate()
    print("end", first.wait(60), flush=True)
    time.sleep(2)
    # an address too long for the command line of the phone's graphics driver comes with a second start
    # and waits for the new browser, also when the lock of one that ended badly is still there
    long = "http://127.0.0.1:8000/tag?long=" + "x" * 200
    lock = app / "data/profile/SingletonLock"  # an end by a signal leaves it
    lock.is_symlink() or lock.symlink_to("gone-1")
    first = subprocess.Popen([*command, long])
    wait(lambda: long in urls())
    time.sleep(5)  # the second start has ended by then
    lines = [b"\0" + p.read_bytes() for p in Path("/proc").glob("[0-9]*/cmdline")]  # qemu's name comes first here
    lines = [line for line in lines if b"\0%b\0" % bytes(app / "helium") in line and b"--type=" not in line]
    assert len(lines) == 1 and long.encode() not in lines[0], (
        "the long address is on the browser's command line",
        lines,
    )
    first.terminate()
    print("a long address came with a second start; end", first.wait(60), flush=True)
    time.sleep(2)
    left = [p.parent.name for p in Path("/proc").glob("[0-9]*/cmdline") if b"/opt/helium/" in p.read_bytes()]
    assert not left, left
    print("OK")


if __name__ == "__main__":
    if sys.argv[1:2] == ["--inside"]:
        inside()
    elif len(sys.argv) == 2:
        package = Path(sys.argv[1]).resolve()
        here = emulated.HERE
        out = here.parent / "dist/package.test"
        out.mkdir(exist_ok=True)
        start = (
            f"mkdir /tmp/fmt && mount -t binfmt_misc none /tmp/fmt && printf '%s' '{emulated.ARM64}' > /tmp/fmt/register && "
            "mount -t tmpfs -o size=1g none /opt && tar -C /opt -xzf /package.tar.gz && exec python3 /test/package.py --inside"
        )
        sys.exit(
            subprocess.run(
                [
                    "docker",
                    "run",
                    "--rm",
                    "--shm-size",
                    "1g",
                    "--memory",
                    "6g",
                    "--cpuset-cpus",
                    "0-11",
                    "-u",
                    f"{os.getuid()}:{os.getgid()}",
                    "--security-opt",
                    "seccomp=unconfined",
                    "--security-opt",
                    "apparmor=unconfined",
                    "--security-opt",
                    "systempaths=unconfined",
                    "-v",
                    f"{here}:/test:ro",
                    "-v",
                    f"{package}:/package.tar.gz:ro",
                    "-v",
                    f"{out}:/out",
                    emulated.IMAGE,
                    "unshare",
                    "-Urm",
                    "sh",
                    "-c",
                    start,
                ],
                check=False,
            ).returncode
        )
    else:
        sys.exit(__doc__)
