"""The part of scroll.py that runs on the phone, with the browser's own Python.

scroll_on_phone.py FOLDER OUT.json [--swipes=a,b] [browser arguments]

Writes swipes into the touch screen's device over a page of its own, and when everything happened
(CLOCK_MONOTONIC, ns).
"""

import http.server
import json
import os
import random
import select
import signal
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path

now = time.monotonic_ns
HERE, OUT = sys.argv[1:3]
SWIPED = next(
    (a.split("=")[1].split(",") for a in sys.argv if a.startswith("--swipes=")),
    ["slow", "normal", "slowing", "fast", "gentle", "normal", "short", "back", "bar", "twice"],
)
ARGS = [a for a in sys.argv[3:] if not a.startswith("--swipes=")]
TOUCH = "/dev/input/event5"
RELAY, REAL = f"{HERE}/relay/wl-relais.py", f"{HERE}/relay/wl-relais-original.py"
random.seed(7)
PAGE = b"""<!doctype html><meta name=viewport content="width=device-width"><title>Scroll</title>
<style>body{margin:0;padding:0 18px;font:17px/1.5 system-ui}h2{margin:30px 0 8px}p{margin:0 0 14px}</style><script>
for (let i = 0; i < 1200; i++) document.write(`<h2>Part ${i}</h2><p>${'The finger moves the page, and the page follows it. '.repeat(5)}</p>`);
let frames = [];
const tick = t => { frames.push([t, scrollY]); requestAnimationFrame(tick); };
requestAnimationFrame(tick);
const post = (what, data) => fetch('/' + what, {method: 'POST', body: JSON.stringify(data)}).then(r => r.json());
(async () => {
  let best = [1e9, 0];
  for (let i = 0; i < 60; i++) { const a = performance.now(), there = await post('clock', 0), b = performance.now();
    if (b - a < best[0]) best = [b - a, there - (a + b) / 2 * 1e6, performance.timeOrigin]; }
  for (;;) { const todo = await post('wait', 0);
    if (todo === 'start') { if (Math.abs(scrollY - 20000) > 12000) scrollTo(0, 20000); frames = []; await post('started', best); }
    else if (todo === 'end') { const f = frames; await post('frames', f); } }
})();</script>"""
commands, answers = [], {}
wake = threading.Condition()


class Server(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def reply(self, body, kind):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        self.reply(PAGE, "text/html")

    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        what, answer = self.path[1:], 0
        if what == "clock":
            answer = now()
        elif what == "wait":
            with wake:
                wake.wait_for(lambda: commands)
                answer = commands.pop()
        else:
            with wake:
                answers[what] = data
                wake.notify_all()
        self.reply(json.dumps(answer).encode(), "application/json")


def tell(command, answer):
    with wake:
        answers.pop(answer, None)
        commands.append(command)
        wake.notify_all()
        assert wake.wait_for(lambda: answer in answers, 20), f"no answer to {command}"
        return answers[answer]


def free():
    """Nobody uses the phone or a browser."""
    with open(TOUCH, "rb") as touch:
        assert not select.select([touch], [], [], 6)[0], "a finger is on the screen"
    assert (
        subprocess.run(["pgrep", "-f", "^/usr/lib/helium/helium "], check=False, stdout=subprocess.DEVNULL).returncode
        == 1
    ), "a browser is running"


def in_front():
    ask = lambda *a: (
        subprocess.run(
            ["dbus-send", "--system", "--print-reply", *a], check=False, capture_output=True, text=True
        ).stdout
    )
    mce = ["--dest=com.nokia.mce", "/com/nokia/mce/request"]
    top = ask(
        "--dest=org.nemomobile.compositor", "/", "org.nemomobile.compositor.privateTopmostWindowProcessId"
    ).split()[-1]
    assert '"unlocked"' in ask(*mce, "com.nokia.mce.request.get_tklock_mode"), "locked"
    assert '"on"' in ask(*mce, "com.nokia.mce.request.get_display_status"), "dark"
    assert HERE in Path(f"/proc/{top}/cmdline").read_text(), "another program is in front"


# The rhythm of the phone's own panel, as measured with a real finger: a report every 11.84 ms, give or take half a
# millisecond, the last one after 9.6 ms, the finger up 9.8 ms later. Not in step with the screen (11.06 ms).
def reports(seconds):
    t = [0.0]
    while t[-1] < seconds * 1000 - 14:
        t.append(t[-1] + min(12.9, max(9.8, random.gauss(11.84, 0.5))))
    return [x / 1000 for x in t] + [t[-1] / 1000 + 0.0096]


# The finger's way in pixels of the screen: it speeds up to `top` (a second) and is lifted at `last`.
def path(seconds, top, last, sign=-1):
    def way(t):
        n = 200
        h = t / n
        x = lambda i: (i + 0.5) * h / seconds
        return h * sum(
            top * min(1, x(i) / 0.25) * (1 if x(i) < 0.6 else 1 + (last / top - 1) * (x(i) - 0.6) / 0.4)
            for i in range(n)
        )

    return lambda: [(t, (1800 if sign < 0 else 700) + sign * way(t)) for t in reports(seconds)]


SWIPES = {
    "slow": path(0.9, 900, 20),
    "normal": path(0.23, 4200, 3500),
    "fast": path(0.12, 9000, 8500),
    "short": path(0.08, 8000, 7000),
    "slowing": path(0.4, 3500, 700),
    "gentle": path(0.5, 1500, 1100),
    "back": path(0.23, 4200, 3500, 1),
}
SWIPES["bar"] = SWIPES["normal"]  # after "back": the bar leaves with it


def swipe(device, points):
    def put(*events):
        os.write(device, b"".join(struct.pack("<qqHHi", 0, 0, *e) for e in (*events, (0, 0, 0))))

    x = 500 + now() // 10**7 % 40  # the driver drops values equal to the last ones
    at = lambda y, i: ((3, 0x35, x + i % 2), (3, 0x36, round(y)), (3, 0x30, 8 + i % 2), (3, 0x3A, 50 + i % 2))

    def wait(due):
        while (left := due - now()) > 0:
            if left > 1_500_000:
                time.sleep((left - 1_200_000) / 1e9)

    start, sent = now() + 5_000_000, []
    for i, (t, y) in enumerate(points()):
        wait(start + round(t * 1e9))
        put(*(((3, 0x2F, 0), (3, 0x39, now() // 10**8 % 60000), (1, 0x14A, 1)) if i == 0 else ()), *at(y, i))
        sent.append((now(), round(y)))
    wait(sent[-1][0] + 9_800_000)
    put((3, 0x2F, 0), (3, 0x39, -1), (1, 0x14A, 0))
    return sent, now()


server = http.server.ThreadingHTTPServer(("127.0.0.1", 18766), Server)
server.daemon_threads = True
threading.Thread(target=server.serve_forever, daemon=True).start()
# When the display controller's interrupt (mtk_cmdq) came: the true rhythm of the screen
IRQ = """
import os, signal, sys, time
f = os.open("/proc/interrupts", os.O_RDONLY); seen = []; last = None
signal.signal(signal.SIGTERM, lambda *_: (print(seen, flush=True), os._exit(0)))
while True:
    t = time.monotonic_ns(); data = b""; os.lseek(f, 0, 0)
    while (i := data.find(b"GICv3 322 ")) < 0: data += os.read(f, 1 << 16)
    line = data[data.rfind(b"\\n", 0, i) + 1:i].split()
    n = sum(int(x) for x in line[1:9])
    if n != last: seen.append([t, time.monotonic_ns(), n]); last = n
    time.sleep(.0004)
"""
free()
display = subprocess.Popen([sys.executable, "-c", IRQ], stdout=subprocess.PIPE)
result = {"args": ARGS, "swipes": []}
log, browser = OUT + ".relay", None
os.rename(RELAY, REAL)
try:
    with open(f"{HERE}/scroll_relay.py") as ours, open(RELAY, "w") as place:
        place.write(ours.read())
    browser = subprocess.Popen(
        [f"{HERE}/helium.sh", "--phone-ui=full", "--mute-audio", *ARGS, "http://127.0.0.1:18766/"],
        env={**os.environ, "SCROLL_LOG": log},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    time.sleep(9)
    device = os.open(TOUCH, os.O_WRONLY)
    # The first swipe moves the strip beside the notch away before the page: not measured.
    in_front()
    swipe(device, SWIPES["slow"])
    time.sleep(1.5)
    for name in SWIPED:
        clock = tell("start", "started")
        time.sleep(0.5)
        in_front()
        if name == "twice":
            swipe(device, SWIPES["normal"])
            time.sleep(0.45)  # the second comes into the glide of the first
        sent, lifted = swipe(device, SWIPES["normal" if name == "twice" else name])
        time.sleep(3)
        clock.append(time.time_ns() - now())
        result["swipes"].append(
            {"name": name, "clock": clock, "finger": sent, "lifted": lifted, "frames": tell("end", "frames")}
        )
    display.terminate()
    result["display"] = json.loads(display.communicate()[0])
    relay = next(
        int(p)
        for p in os.listdir("/proc")
        if p.isdigit() and os.access(f"/proc/{p}/cmdline", os.R_OK) and RELAY in Path(f"/proc/{p}/cmdline").read_text()
    )
    os.kill(relay, signal.SIGUSR1)
    for _ in range(50):
        if os.path.exists(log):
            break
        time.sleep(0.2)
    result["relay"] = json.loads(Path(log).read_text())
    os.remove(log)
    with open(OUT, "w") as f:
        json.dump(result, f)
finally:
    display.kill()
    if browser:
        browser.terminate()
        try:
            browser.wait(10)
        except subprocess.TimeoutExpired:
            browser.kill()
    os.replace(REAL, RELAY)
