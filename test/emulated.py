#!/usr/bin/env python3
"""Runs a packed arm64 build on the PC under qemu and checks what websites see.

  uv run --no-project test/emulated.py NAME [--stock]     NAME as in build.py pack

Slow, software drawing only: the phone's GPU, keyboard and touch are not tested here.
Leaves a picture of the window in dist/NAME.test/, named by its time.
--stock: the unchanged Helium, only that it starts and loads a page.
"""

import hashlib
import io
import json
import os
import subprocess
import sys
import threading
import time
import urllib.request
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
IMAGE = "helium-jolla-test"
# arm64 programs start through qemu, registered only in this container's own namespace
ARM64 = (
    r":arm64:M::\x7fELF\x02\x01\x01\x00\x00\x00\x00\x00\x00\x00\x00\x00\x02\x00\xb7\x00"
    r":\xff\xff\xff\xff\xff\xff\xff\x00\xff\xff\xff\xff\xff\xff\xff\xff\xfe\xff\xff\xff:/usr/bin/qemu-aarch64-static:F"
)
WIDTH, HEIGHT = 413, 875  # what is left of the phone's screen at scale 2.5
FLAGS = [
    "--enable-viewport",
    "--use-mobile-user-agent",
    "--enable-features=OverlayScrollbar:mode/overlay",
    "--top-chrome-touch-ui=enabled",
    "--touch-events=enabled",
    # as in helium.sh: a no without a question for the location, notifications and the camera
    "--force-fieldtrials=PermissionsKillSwitch/Blocked",
    "--force-fieldtrial-params=PermissionsKillSwitch.Blocked:Geolocation/blocked/Notifications/blocked/VideoCapture/blocked",
]
SEEN = {}


class Pages(BaseHTTPRequestHandler):
    def do_GET(self):
        SEEN.setdefault(self.path, dict(self.headers))
        if self.path == "/video.webm":
            return self.answer((HERE / "video.webm").read_bytes(), "video/webm")
        if self.path == "/tone.wav":
            return self.answer(tone(), "audio/wav")
        if self.path == "/endless.bin":
            self.send_response(200)
            self.send_header("Content-Disposition", "attachment")
            self.end_headers()
            try:
                while True:
                    self.wfile.write(bytes(65536))
                    time.sleep(0.5)
            except OSError:  # the browser is gone
                return
        if self.path == "/upload-tag":
            return self.answer((HERE / "upload.html").read_bytes(), "text/html")
        if self.path == "/secret" and "Authorization" not in self.headers:
            self.send_response(401)
            self.send_header("WWW-Authenticate", 'Basic realm="A Secret Page"')
            self.send_header("Content-Length", "0")
            return self.end_headers()
        tag = '<meta name="viewport" content="width=device-width,initial-scale=1">' if "tag" in self.path else ""
        # for phone_window.py: something to scroll, and an address that is on every block list
        rest = "<p>hello" * (300 if "long" in self.path else 1)
        if self.path == "/long-tag":
            rest += '<footer style="position:fixed;left:0;right:0;bottom:0;height:20px;background:#118844"></footer>'
        if "ads" in self.path:
            rest += '<script src="https://googleads.g.doubleclick.net/pagead/ads.js"></script>'
        if "header" in self.path:  # one that sticks, on a dark page
            rest = (
                "<style>body{margin:0;background:#101820}header{position:sticky;top:0;height:50px;background:#aa2211}</style>"
                f"<header>Header</header>{rest}"
            )
        if "cover" in self.path:  # draws beside the notch itself
            tag = tag.replace("initial-scale=1", "initial-scale=1,viewport-fit=cover")
            rest = f"<style>body{{margin:0;padding-top:env(safe-area-inset-top);background:#ffcc00}}</style>{rest}"
        if "full" in self.path:  # things to put into full screen: a click does it, and another one ends it
            rest = (
                """<style>body{margin:0;background:#eee}div{background:#24c;height:100px}video,canvas{width:100%;display:block}</style>
                    <p style="height:80px;margin:0"><!-- Chromium scrolls up by a video that has begun above the screen --></p>
                    <video src="/video.webm" preload="auto"></video><div>div</div><canvas width="300" height="100"></canvas><script>
                    const context = document.querySelector('canvas').getContext('2d');
                    context.fillStyle = '#c42'; context.fillRect(0, 0, 300, 100);
                    for (const e of document.querySelectorAll('video, div, canvas'))
                      e.onclick = () => document.fullscreenElement ? document.exitFullscreen() : e.requestFullscreen();
                    </script>"""
                + rest
            )
        if "wide" in self.path:  # wider than a phone, as a website for a desktop is
            rest = '<div style="width:1100px;height:60px;background:#c22"></div>' + rest
        if "marks" in self.path:  # both edges, the middle and the top
            rest = """<style>body{margin:0}i{position:fixed;top:0;bottom:0;width:8px;background:#0cc}</style>
                    <i style="left:0"></i><i style="right:0;background:#cc0"></i><i style="left:calc(50% - 4px);background:#c0c"></i>
                    <i style="left:0;width:auto;right:0;height:20px;background:#f60"></i>"""
        self.answer(f"<!doctype html>{tag}<title>ok</title>{rest}".encode(), "text/html")

    def do_POST(self):
        """Says how much came."""
        self.answer(str(len(self.rfile.read(int(self.headers["Content-Length"])))).encode(), "text/plain")

    def answer(self, body, kind):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def relay():
    """Where package.py keeps the relay with our patch. Outside the container only."""
    patch = hashlib.sha256((HERE.parent / "package/relay.patch").read_bytes()).hexdigest()[:8]
    return HERE.parent / f"dist/relay-0.3.0-{patch}"


def tone(seconds=20):
    """Chromium makes a player only for what has sound and is not over at once."""
    file = io.BytesIO()
    with wave.open(file, "wb") as sound:
        sound.setnchannels(1)
        sound.setsampwidth(1)
        sound.setframerate(8000)
        sound.writeframes(bytes(128 + 20 * (i // 10 % 2) for i in range(8000 * seconds)))
    return file.getvalue()


def wait(what, seconds=240):
    end = time.time() + seconds
    while time.time() < end:
        try:
            if value := what():
                return value
        except (OSError, ValueError):
            pass
        time.sleep(1)
    raise SystemExit("timed out\n" + Path("/tmp/helium.log").read_text()[-3000:])


def inside(stock):
    import websocket  # Debian's python3-websocket, in the container only

    server = ThreadingHTTPServer(("127.0.0.1", 8000), Pages)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    os.environ.update(XDG_RUNTIME_DIR="/tmp/run", HOME="/tmp/home", WAYLAND_DISPLAY="wayland-1")
    Path("/tmp/run").mkdir(mode=0o700, exist_ok=True)
    Path("/tmp/weston.ini").write_text("[shell]\npanel-position=none\nbackground-color=0xff000000\n")
    subprocess.Popen(
        [
            "weston",
            "--backend=headless",
            f"--width={WIDTH}",
            f"--height={HEIGHT}",
            "--socket=wayland-1",
            "--config=/tmp/weston.ini",
            "--idle-time=0",
            "--renderer=pixman",
            "--debug",
        ],
        stdout=open("/tmp/weston.log", "w"),  # noqa: SIM115    until the end
        stderr=subprocess.STDOUT,
    )
    wait(lambda: Path("/tmp/run/wayland-1").exists(), 20)
    log = open("/tmp/helium.log", "w")  # noqa: SIM115    until the end
    subprocess.Popen(
        [
            "/build/helium",
            "--ozone-platform=wayland",
            "--no-sandbox",
            "--no-zygote",
            "--disable-gpu",
            "--in-process-gpu",
            "--no-first-run",
            "--start-maximized",
            "--password-store=basic",
            "--user-data-dir=/tmp/profile",
            "--remote-debugging-port=9333",
            "--remote-allow-origins=*",
            *([] if stock else FLAGS),
            "http://127.0.0.1:8000/tag",
        ],
        stdout=log,
        stderr=log,
    )
    tabs = lambda: json.load(urllib.request.urlopen("http://127.0.0.1:9333/json", timeout=5))
    tab = wait(lambda: next((t for t in tabs() if t["type"] == "page" and t["title"] == "ok"), None))
    ws = websocket.create_connection(tab["webSocketDebuggerUrl"], timeout=120)
    count = 0

    def call(method, **params):
        nonlocal count
        count += 1
        ws.send(json.dumps({"id": count, "method": method, "params": params}))
        while (answer := json.loads(ws.recv())).get("id") != count:
            pass
        if "result" not in answer:  # a page that is just being left: wait() asks again
            raise ValueError(answer["error"])
        return answer["result"]

    def js(code):
        return call("Runtime.evaluate", expression=code, awaitPromise=True, returnByValue=True)["result"].get("value")

    look = """({ua: navigator.userAgent, mobile: navigator.userAgentData.mobile, platform: navigator.userAgentData.platform,
                width: innerWidth, layout: document.documentElement.clientWidth, dpr: devicePixelRatio, touch: navigator.maxTouchPoints,
                bar: (() => { const d = document.createElement('div'); d.style.cssText = 'overflow:scroll;width:99px;height:99px';
                              document.body.append(d); const w = d.offsetWidth - d.clientWidth; d.remove(); return w })()})"""
    tagged = js(look)
    js("location.href = '/plain'")
    wait(lambda: js("location.pathname + document.readyState") == "/plaincomplete")
    plain = js(look)
    hints = {k: v for k, v in SEEN["/tag"].items() if k.lower().startswith("sec-ch") or k == "User-Agent"}
    print(
        json.dumps(
            {
                "version": call("Browser.getVersion")["product"],
                "with viewport tag": tagged,
                "without": plain,
                "headers": hints,
            },
            indent=1,
        )
    )
    if stock:
        assert "X11; Linux" in tagged["ua"] and not tagged["mobile"]
    else:
        assert "(Linux; Android 10; K)" in tagged["ua"] and " Mobile Safari/" in tagged["ua"], tagged["ua"]
        assert hints["User-Agent"] == tagged["ua"]
        assert hints["Sec-Ch-Ua-Mobile" if "Sec-Ch-Ua-Mobile" in hints else "sec-ch-ua-mobile"] == "?1"
        assert tagged["mobile"] and tagged["platform"] == "Android"
        assert tagged["layout"] < 500, "the viewport tag does not count"
        assert plain["layout"] == 980, "a page without the tag is not laid out 980 wide"
        assert tagged["bar"] == 0, "scrollbars take room"
    # a second start, as from a link in another app, must hand its address to the running browser
    windows = lambda: {
        call("Browser.getWindowForTarget", targetId=t["id"])["windowId"] for t in tabs() if t["type"] == "page"
    }
    for address in ["http://127.0.0.1:8000/link", *([] if stock else ["chrome://settings/"])]:
        subprocess.run(
            [
                "/build/helium",
                "--ozone-platform=wayland",
                "--no-sandbox",
                "--no-zygote",
                "--user-data-dir=/tmp/profile",
                address,
            ],
            stdout=log,
            stderr=log,
            timeout=120,
            check=True,
        )
        wait(lambda address=address: any(t["url"] == address for t in tabs()), 60)
    assert len(windows()) == 1, "the link opened a second window"
    time.sleep(5)
    subprocess.run(["weston-screenshooter"], cwd="/out", check=True)
    print("OK")


def outside(name, *rest, script="emulated.py", pictures=None):
    pictures = HERE.parent / "dist" / (pictures or f"{name}.test")
    pictures.mkdir(parents=True, exist_ok=True)
    run = [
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
        f"{HERE}:/test:ro",
        "-v",
        f"{HERE.parent}/dist/{name}:/build:ro",
        "-v",
        f"{relay()}:/relay:ro",
        "-v",
        f"{pictures}:/out",
        IMAGE,
    ]
    start = (
        f"mkdir /tmp/fmt && mount -t binfmt_misc none /tmp/fmt && printf '%s' '{ARM64}' > /tmp/fmt/register && "
        f"exec python3 /test/{script} --inside " + " ".join(rest)
    )
    subprocess.run(["docker", "build", "-q", "-t", IMAGE, HERE], check=True, stdout=subprocess.DEVNULL)
    sys.exit(subprocess.run([*run, "unshare", "-Urm", "sh", "-c", start], check=False).returncode)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--inside"]:
        inside("--stock" in sys.argv)
    elif len(sys.argv) > 1:
        outside(*sys.argv[1:])
    else:
        sys.exit(__doc__)
