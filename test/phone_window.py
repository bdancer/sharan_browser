#!/usr/bin/env python3
"""Runs a packed arm64 build on the PC under qemu with --phone-ui and goes through the interface.

  uv run --no-project test/phone_window.py NAME           NAME as in build.py pack
  uv run --no-project test/phone_window.py NAME --full    instead: into full screen and out of it, each way
  uv run --no-project test/phone_window.py NAME --wide    instead: the phone is held sideways, and the home screen turns the window
  uv run --no-project test/phone_window.py NAME --look    instead: places and colors, measured in the pictures
  uv run --no-project test/phone_window.py NAME --pages   instead: each built-in page, also in other themes
  uv run --no-project test/phone_window.py NAME --files   instead: a website asks for files
  uv run --no-project test/phone_window.py NAME --questions  instead: other questions and errors, only pictures
  uv run --no-project test/phone_window.py NAME --held    instead: the menus of things that a finger holds
  uv run --no-project test/phone_window.py NAME --newtab  instead: the start page, Remove for what a finger holds there, its switches
  uv run --no-project test/phone_window.py NAME --bar     instead: where a finger may touch the bar, and fingers that the shell takes over
  uv run --no-project test/phone_window.py NAME --hidden  instead: a window that the shell hides draws nothing
  uv run --no-project test/phone_window.py NAME --top     instead: pictures of the bar at the upper edge
  uv run --no-project test/phone_window.py NAME --restart  instead: ended and started again, with the phone turned in between
  uv run --no-project test/phone_window.py NAME --end     instead: the media player on the bus, and that the program ends with its window
  uv run --no-project test/phone_window.py NAME --real    pictures of public websites instead, nothing is checked

The window has the size and scale of the phone's screen, a mouse stands in for the finger, and
the drawing is software. So this shows that the parts are there and where, not how they feel.
Leaves numbered pictures in dist/NAME.phone/TIME/.
"""

import json
import os
import signal
import socket
import struct
import subprocess
import sys
import threading
import time
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

import phone_look
import phone_pages
from emulated import FLAGS, Pages, outside, wait

WIDTH, HEIGHT = 413, 909
BAR, BAR_HEIGHT = HEIGHT - 8 - 24, 64  # the middle of the address
FOOTER = (0x11, 0x88, 0x44)
NOTCH = 68 / 2.5  # 27 units, in whole pixels
# Buttons of 48 from 408 to the left, a gap of 4, the shield at the end of the address: phone_bar.cc
TABS, MENU, SHIELD, ADDRESS = 408 - 72, 408 - 24, 408 - 144 - 4 - 24, 120
NEW_TAB = TABS - 48
KEY, TOP_KEY = "/apps/phone-home/colors", "/apps/helium/top-is-light"
LIGHT = {
    "id": "solarized-light",
    "panel": "#d9eee8d5",
    "on": "#073642",
    "sub": "#5A686C",
    "sheet": "#f2eee8d5",
    "line": "#E4DDC8",
    "press": "#F8F3E7",
    "chip": "#F8F3E7",
    "menu": "#FEFAF1",
    "onMenu": "#073642",
    "bad": "#C22C29",
    "accent": "#1D6AA0",
    "onAccent": "#ffffff",
    "shade": "#faebe5d1",
    "page": "#EBE5D1",
    "light": "1",
}


class Mouse:
    """A mouse that stays plugged in: the browser forgets one that is gone after each click.

    Speaks to the compositor itself, through wlr-virtual-pointer-unstable-v1.
    """

    LEFT = 0x110  # BTN_LEFT
    screen = WIDTH, HEIGHT

    def __init__(self):
        self.socket = socket.socket(socket.AF_UNIX)
        self.socket.connect(f"{os.environ['XDG_RUNTIME_DIR']}/{os.environ['WAYLAND_DISPLAY']}")
        self.send(1, 1, 2)  # wl_display.get_registry
        self.send(1, 0, 3)  # wl_display.sync
        data, manager = b"", None
        while True:
            data += self.socket.recv(65536)
            while len(data) >= 8 and len(data) >= (size := struct.unpack_from("<I", data, 4)[0] >> 16):
                sender, body, data = struct.unpack_from("<I", data)[0], data[8:size], data[size:]
                if sender == 2 and b"zwlr_virtual_pointer_manager_v1\0" in body:
                    manager = body
                elif sender == 3:
                    assert manager, "the compositor has no virtual mouse"
                    # wl_registry.bind with the same name and interface, version 1, as object 4
                    self.send(2, 0, body=manager[:-4] + struct.pack("<II", 1, 4))
                    self.send(4, 0, 0, 5)  # create_virtual_pointer
                    return

    def send(self, target, request, *words, body=b""):
        body = body or struct.pack(f"<{len(words)}I", *words)
        self.socket.sendall(struct.pack("<II", target, (8 + len(body)) << 16 | request) + body)

    def event(self, request, *words):
        self.send(5, request, int(time.monotonic() * 1000) & 0xFFFFFFFF, *words)
        self.send(5, 4)  # frame
        time.sleep(0.05)

    def move(self, x, y):
        self.event(1, round(x), round(y), *self.screen)

    def click(self, x, y):
        self.move(x, y)
        self.event(2, self.LEFT, 1)
        self.event(2, self.LEFT, 0)


def inside(part):
    real = part == "--real"
    import websocket  # Debian's python3-websocket, in the container only

    server = ThreadingHTTPServer(("127.0.0.1", 8000), Pages)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    os.environ.update(
        XDG_RUNTIME_DIR="/tmp/run",
        HOME="/tmp/home",
        WLR_BACKENDS="headless",
        WLR_RENDERER="pixman",
        WLR_LIBINPUT_NO_DEVICES="1",
        DBUS_SESSION_BUS_ADDRESS="unix:path=/tmp/run/bus",
    )
    Path("/tmp/run").mkdir(mode=0o700, exist_ok=True)
    Path("/tmp/home/.config").mkdir(parents=True, exist_ok=True)
    Path("/tmp/home/.config/user-dirs.dirs").write_text(
        "".join(
            f'XDG_{name.upper()}_DIR="$HOME/{folder}"\n'
            for name, folder in (
                ("download", "Downloads"),
                ("documents", "Documents"),
                ("pictures", "Pictures"),
                ("videos", "Videos"),
                ("music", "Music"),
            )
        )
    )
    subprocess.Popen(["dbus-daemon", "--session", "--nofork", "--address=unix:path=/tmp/run/bus"])
    wait(lambda: Path("/tmp/run/bus").exists(), 20)
    Path("/tmp/sway").write_text(
        "output HEADLESS-1 mode 1032x2272 scale 2.5\nseat * hide_cursor 300\ndefault_border none\nxwayland disable\n"
    )
    sway = open("/tmp/sway.log", "w")  # noqa: SIM115    until the end
    subprocess.Popen(["sway", "-c", "/tmp/sway"], stdout=sway, stderr=subprocess.STDOUT)
    os.environ["WAYLAND_DISPLAY"] = wait(lambda: next(Path("/tmp/run").glob("wayland-?"), None), 20).name
    mouse = Mouse()
    click = mouse.click
    phone = "/tmp/run/wayland-phone"
    shell = subprocess.Popen(
        [sys.executable, "/test/sailfish.py", "/relay", phone, f"/tmp/run/{os.environ['WAYLAND_DISPLAY']}"]
    )
    wait(Path(phone).exists, 20)
    log = open("/tmp/helium.log", "w")  # noqa: SIM115    until the end
    start = lambda url: subprocess.Popen(
        [
            "/build/helium",
            "--ozone-platform=wayland",
            "--no-sandbox",
            "--no-zygote",
            "--disable-gpu",
            "--in-process-gpu",
            "--no-first-run",
            "--password-store=basic",
            "--user-data-dir=/tmp/profile",
            "--phone-ui=full",
            "--phone-package=0.0.0",
            "--remote-debugging-port=9333",
            "--remote-allow-origins=*",
            "--test-type",  # no strip about --no-sandbox
            "--renderer-process-limit=3",
            "--use-fake-device-for-media-stream",  # a camera and a microphone
            *(["--phone-bar-top"] if part == "--top" else []),
            *FLAGS,
            url,
        ],
        stdout=log,
        stderr=log,
        env={**os.environ, "WAYLAND_DISPLAY": phone}
        if part in ("--full", "--held", "--newtab", "--bar", "--hidden")
        else None,
    )
    helium = start("chrome://newtab" if real else "http://127.0.0.1:8000/tag")
    tabs = lambda: json.load(urllib.request.urlopen("http://127.0.0.1:9333/json", timeout=60))

    def call(match, *messages):
        tab = wait(lambda: next((t for t in tabs() if match in t["url"] or match == t["id"]), None), 60)
        ws = websocket.create_connection(tab["webSocketDebuggerUrl"], timeout=120)
        for message in messages:
            ws.send(json.dumps({"id": 1, **message}))
            while (answer := json.loads(ws.recv())).get("id") != 1:
                pass
            time.sleep(0.03)
        ws.close()
        return answer["result"]

    def script(match, code):
        return call(match, {"method": "Runtime.evaluate", "params": {"expression": code, "returnByValue": True}})[
            "result"
        ].get("value")

    def drag(match, start, end):
        """A finger on the website, 20 steps up or down."""
        touch = lambda kind, *points: {
            "method": "Input.dispatchTouchEvent",
            "params": {"type": kind, "touchPoints": points},
        }
        steps = [touch("touchMove", {"x": 200, "y": start + (end - start) * i // 20}) for i in range(1, 21)]
        call(match, touch("touchStart", {"x": 200, "y": start}), *steps, *steps[-1:] * 10, touch("touchEnd"))

    def sway(*words):
        socket_path = next(Path("/tmp/run").glob("sway-ipc.*.sock"))
        subprocess.run(["swaymsg", "-s", str(socket_path), *words], check=True, stdout=subprocess.DEVNULL)

    count = 0

    def picture(name, seconds=6):
        nonlocal count
        count += 1
        if real:
            mouse.move(2, HEIGHT - 2)  # no hover on the website
        time.sleep(seconds)
        subprocess.run(["grim", f"/out/{count}-{name}.png"], check=True)
        assert helium.poll() is None, Path("/tmp/helium.log").read_text()[-3000:]
        print("picture", name, flush=True)

    def pixel(x, y):
        """The color in the last picture's place, in units."""
        data = subprocess.run(["grim", "-t", "ppm", "-"], check=True, capture_output=True).stdout
        width = int(data.split(maxsplit=3)[1])
        start = len(data) - width * int(data.split(maxsplit=3)[2]) * 3
        at = start + (int(y * 2.5) * width + int(x * 2.5)) * 3
        return tuple(data[at : at + 3])

    def top_is_light():
        return subprocess.run(["dconf", "read", TOP_KEY], check=True, capture_output=True, text=True).stdout.strip()

    wrong = []

    def light(expected):
        """What the home screen is told, checked at the end."""
        if (seen := top_is_light()) != expected:
            wrong.append(f"top-is-light is {seen or 'missing'} and not {expected} after picture {count}")

    def type_(*keys):
        """The keyboard stays plugged in for a while: without one the window is not active."""
        subprocess.Popen(["wtype", "-s", "800", *keys, "-s", "20000"])
        time.sleep(3)

    def shown(name):
        picture(f"{name}-opens", 3)
        wait(lambda: script("chrome://phone/", f"!document.querySelector('#{name}').hidden"), 60)

    def finger(x, y, to_x=None, to_y=None, hold=0, cancel=False):
        """A real one, as the phone's compositor reports it."""
        Path(f"{phone}.finger").write_text(
            f"{x} {y} {x if to_x is None else to_x} {y if to_y is None else to_y} {hold} {'cancel' if cancel else ''}"
        )
        shell.send_signal(signal.SIGUSR1)
        time.sleep(1.5 + hold)

    def tell(what):
        """The shell: "hide" and "show" a window, or "commits", see sailfish.py."""
        Path(f"{phone}.finger").write_text(what)
        shell.send_signal(signal.SIGUSR1)
        time.sleep(1)

    def turn(transform):
        """The phone, as in wl_output.transform."""
        Path(f"{phone}.finger").write_text(f"turn {transform}")
        shell.send_signal(signal.SIGUSR1)
        time.sleep(4)

    press = lambda what: script("chrome://phone/", f"document.querySelector('{what}').click()")
    if real:
        new_tab = lambda url: urllib.request.urlopen(
            urllib.request.Request(f"http://127.0.0.1:9333/json/new?{url}", method="PUT")
        )
        picture("real-start", 40)
        call("chrome://newtab", {"method": "Page.navigate", "params": {"url": "https://en.wikipedia.org/wiki/Helium"}})
        time.sleep(30)
        script("wiki/Helium", "location.reload()")  # Wikimedia often refuses the first visit of a new profile
        picture("real-article", 45)
        drag("wiki/Helium", 700, 200)
        picture("real-article-scrolled", 15)
        new_tab("https://hackaday.com/")
        picture("real-dark", 60)
        new_tab("https://www.theregister.com/")
        picture("real-news", 60)
        drag("theregister", 600, 150)
        picture("real-news-scrolled")
        drag("theregister", 300, 500)
        time.sleep(3)
        click(SHIELD, BAR)
        picture("real-shield", 8)
        click(WIDTH // 2, 100)
        new_tab("https://commons.wikimedia.org/wiki/File:Big_Buck_Bunny_4K.webm")
        time.sleep(30)
        script("commons", "location.reload()")
        picture("real-video", 45)
        new_tab("https://en.wikipedia.org/wiki/Wikipedia")
        picture("real-wikipedia", 45)
        click(TABS, BAR)
        picture("real-tabs", 15)
        press("#new")
        picture("real-start-used", 15)
        click(TABS, BAR)
        time.sleep(6)
        click(WIDTH // 4, 250)
        time.sleep(6)
        subprocess.Popen(["wtype", "-s", "4000", "wiki", "-s", "30000"])
        time.sleep(1)
        click(ADDRESS, BAR)
        picture("real-suggestions", 15)
        print("OK")
        return

    if part:
        wait(lambda: script("/tag", "document.readyState") == "complete")
        time.sleep(10)
        next(
            getattr(module, part.strip("-")) for module in (phone_look, phone_pages) if hasattr(module, part.strip("-"))
        )(SimpleNamespace(**globals(), **locals()))
        print("OK")
        return

    dark = "matchMedia('(prefers-color-scheme: dark)').matches"
    wait(lambda: script("/tag", "document.readyState") == "complete")
    script("/tag", "window.same = true")
    picture("website", 20)
    assert script("/tag", "innerWidth") == WIDTH - 1  # 412.8
    page_height = script("/tag", "innerHeight")
    assert abs(page_height - (HEIGHT - BAR_HEIGHT - NOTCH)) <= 1, page_height
    assert pixel(20, 5) == (255, 255, 255), pixel(20, 5)
    light("true")
    assert script("/tag", dark), "without the key the theme is dark"
    subprocess.run(["dconf", "write", KEY, f"'{json.dumps(LIGHT)}'"], check=True)
    wait(lambda: not script("/tag", dark), 60)
    assert script("/tag", "window.same"), "the website was loaded again"
    picture("light-theme")
    click(TABS, BAR)
    shown("tabs")
    assert script("chrome://phone/", "document.querySelectorAll('.tab').length") == 1
    assert script("chrome://phone/", "getComputedStyle(document.body).color") == "rgb(7, 54, 66)"
    picture("tabs")
    subprocess.run(["dconf", "reset", KEY], check=True)
    wait(lambda: script("chrome://phone/", "getComputedStyle(document.body).color") == "rgb(213, 220, 250)", 60)
    click(WIDTH // 4, 250)  # the card
    picture("back")
    click(MENU, BAR)
    shown("menu")
    picture("menu")
    close_sheet = lambda: (click(WIDTH // 2, 100), time.sleep(5))
    close_sheet()

    # the ad blocker counts
    script("/tag", "location.href = '/ads-tag'")
    wait(lambda: script("/ads-tag", "document.readyState") == "complete")
    time.sleep(5)
    click(SHIELD, BAR)
    shown("shield")
    picture("shield")
    blocked = script("chrome://phone/", "document.querySelector('#blocked').textContent")
    assert blocked.startswith("1 ad "), blocked
    lock = script("chrome://phone/", "document.querySelector('#connection use').getAttribute('href')")
    assert lock == "#i-lock-open", f"a connection without encryption has the sign {lock}"
    close_sheet()

    # the bar leaves with the website and comes back
    script("/ads-tag", "location.href = '/long-tag'")
    wait(lambda: script("/long-tag", "document.readyState") == "complete")
    time.sleep(5)
    heights = lambda match: (script(match, "innerHeight"), script(match, "scrollY"))
    seen = [heights("/long-tag")]
    drag("/long-tag", 600, 300)
    picture("bar-left")
    assert pixel(300, HEIGHT - 12) == FOOTER, pixel(300, HEIGHT - 12)  # fixed to the lower edge
    seen.append(heights("/long-tag"))
    drag("/long-tag", 300, 400)
    picture("bar-back")
    assert pixel(300, HEIGHT - BAR_HEIGHT - 6) == FOOTER and pixel(300, HEIGHT - BAR_HEIGHT - 26) == (255, 255, 255)
    seen.append(heights("/long-tag"))
    drag("/long-tag", 300, 800)
    picture("strip-back")
    seen.append(heights("/long-tag"))
    print("height and scroll offset of the website: at the top, down, up, at the top", seen, flush=True)
    assert seen[0] == seen[3] and abs(seen[1][0] - HEIGHT) <= 1 and seen[1][1] > 200 and seen[2][1] > 50, seen

    # a header that sticks stays below the notch, and its color is above it
    script("/long-tag", "location.href = '/header-long-tag'")
    wait(lambda: script("/header-long-tag", "document.readyState") == "complete")
    picture("header", 6)
    assert pixel(20, 5) == (0xAA, 0x22, 0x11), pixel(20, 5)
    light("false")
    drag("/header-long-tag", 600, 300)
    picture("header-scrolled")
    print(
        "with a header",
        heights("/header-long-tag"),
        pixel(20, 5),
        pixel(20, NOTCH + 45),
        pixel(20, HEIGHT - 5),
        flush=True,
    )
    assert abs(heights("/header-long-tag")[0] - (HEIGHT - NOTCH)) <= 1
    assert pixel(20, 5) == pixel(400, NOTCH + 45) == (0xAA, 0x22, 0x11) and pixel(400, HEIGHT - 5) == (0x10, 0x18, 0x20)

    # a website that draws beside the notch itself
    script("/header-long-tag", "location.href = '/cover-long-tag'")
    wait(lambda: script("/cover-long-tag", "document.readyState") == "complete")
    picture("cover")
    assert script("/cover-long-tag", "getComputedStyle(document.body).paddingTop") == "27px"
    assert abs(heights("/cover-long-tag")[0] - (HEIGHT - BAR_HEIGHT)) <= 1, heights("/cover-long-tag")
    assert pixel(20, 5) == (0xFF, 0xCC, 0)
    light("true")
    # nothing is above this website, and so it is everywhere with plain --phone-ui
    seen = []
    for start, end in (600, 300), (300, 450):
        drag("/cover-long-tag", start, end)
        time.sleep(6)
        seen.append(heights("/cover-long-tag"))
    print("without a strip: down, up", seen, flush=True)
    assert abs(seen[0][0] - HEIGHT) <= 1 and abs(seen[1][0] - (HEIGHT - BAR_HEIGHT)) <= 1 and seen[1][1] > 50, seen
    script("/cover-long-tag", "location.href = '/long-tag'")
    wait(lambda: script("/long-tag", "document.readyState") == "complete")

    click(MENU, BAR)
    shown("menu")
    press("#menu [data-command=findInPage]")
    time.sleep(3)
    type_("hell")
    picture("find")
    type_("-k", "Escape")
    script("/long-tag", "setTimeout(() => confirm('Leave this page?'), 100)")
    picture("dialog")
    type_("-k", "Escape")
    time.sleep(3)

    # Site Identity: the name and the hints say the same
    says = "[navigator.userAgentData.platform, navigator.userAgentData.mobile, /Android|Mobile/.test(navigator.userAgent)].join()"
    assert script("/long-tag", says) == "Android,true,true", script("/long-tag", says)
    for identity, expected in ("desktop", "Linux,false,false"), ("phone", "Android,true,true"):
        click(MENU, BAR)
        shown("menu")
        press("#menu #identityRow")
        shown("identity")
        press(f"#identity [data-identity={identity}]")
        time.sleep(8)
        assert script("/long-tag", says) == expected, (script("/long-tag", says), expected)

    subprocess.Popen(["wtype", "-s", "4000", "127", "-s", "20000"])  # before the click, see type_()
    time.sleep(1)
    click(ADDRESS, HEIGHT - 4)  # below the address, which takes it
    picture("suggestions", 12)
    click(WIDTH // 2, 300)  # on the website: the address is as before
    picture("address-left")

    # Close All Tabs: Undo keeps them, otherwise a new tab is left
    click(TABS, BAR)
    shown("tabs")
    press("#closeAll")
    picture("undo", 2)
    press("#undo")
    time.sleep(8)
    assert any("/long-tag" in tab["url"] for tab in tabs()), "Undo did not keep the tab"
    press("#closeAll")
    wait(lambda: not any("/long-tag" in tab["url"] for tab in tabs()), 60)
    picture("new-tab")
    click(WIDTH // 4, 250)  # its card
    time.sleep(5)

    for command in "settings", "history", "downloads", "bookmarks":
        click(MENU, BAR)
        shown("menu")
        press(f"#menu [data-command={command}]")
        picture(command, 10)

    before = {tab["id"] for tab in tabs()}
    private = lambda: [
        tab["id"]
        for tab in tabs()
        if tab["id"] not in before and tab["type"] == "page" and tab["url"] != "chrome://phone/"
    ]
    cookie = "document.cookie"

    def private_tab():
        sway("workspace", "2")  # or the two windows would share the screen
        press("#menu [data-command=newPrivateTab]")
        (tab,) = wait(private, 60)
        time.sleep(10)
        call(tab, {"method": "Page.navigate", "params": {"url": "http://127.0.0.1:8000/tag"}})
        time.sleep(8)
        return tab

    tab = private_tab()
    picture("private", 5)
    # private tabs forget what they know when the last of them is closed
    script(tab, "document.cookie = 'known=1; max-age=3600'")
    assert script(tab, cookie) == "known=1", script(tab, cookie)
    click(TABS, BAR)
    time.sleep(8)
    sheet = wait(
        lambda: next((t["id"] for t in tabs() if t["url"] == "chrome://phone/" and t["id"] not in before), None), 60
    )
    script(sheet, "document.querySelector('#closeAll').click()")
    for _ in range(60):
        if not private():
            break
        time.sleep(1)
    else:
        raise SystemExit("the private window stays when its last tab is closed")
    sway("workspace", "1")
    picture("private-closed", 5)
    tab = private_tab()
    assert script(tab, cookie) == "", f"a new private tab knows what the closed ones knew: {script(tab, cookie)}"
    picture("private-again", 5)
    assert not wrong, wrong
    print("OK")


if __name__ == "__main__":
    PARTS = (
        "--full",
        "--wide",
        "--look",
        "--pages",
        "--files",
        "--questions",
        "--held",
        "--newtab",
        "--bar",
        "--hidden",
        "--top",
        "--restart",
        "--end",
        "--real",
    )
    if sys.argv[1:2] == ["--inside"]:
        inside(*sys.argv[2:] or [None])
    elif len(sys.argv) == 2 or len(sys.argv) == 3 and sys.argv[2] in PARTS:
        outside(
            *sys.argv[1:],
            script="phone_window.py",
            pictures=f"{sys.argv[1]}.phone/{time.strftime('%m%d-%H%M%S')}{''.join(sys.argv[2:])}",
        )
    else:
        sys.exit(__doc__)
