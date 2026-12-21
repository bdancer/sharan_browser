# /// script
# dependencies = ["playwright"]
# ///
"""Tries chrome://phone in an ordinary Chrome, with the browser's side stubbed.

  CHROME=<path of Chrome> uv run test/phone_page.py PAGE_FOLDER [PICTURE_FOLDER]

Checks what the page sends for each touch. With a second folder it also writes
pictures, in the phone's size and simulated: the notch in them is drawn here.
"""

import functools
import http.server
import json
import os
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

PAGE = Path(sys.argv[1]).resolve()
OUT = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else None
SIZE = {"width": 413, "height": 909}  # 1032 x 2272 px at 2.5

STUB = """window.sent = [];
window.chrome = Object.assign(window.chrome || {}, {send: (name, args = []) => sent.push([name, ...args])});"""


def shot(hue, title):  # a made-up website
    svg = (
        f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 413 480'><rect width='413' height='480' fill='white'/>"
        f"<rect width='413' height='170' fill='hsl({hue} 45% 55%)'/><text x='18' y='215' font-family='sans-serif' font-weight='700' "
        f"font-size='27'>{title}</text>"
        + "".join(
            f"<rect x='18' y='{y}' width='{w}' height='12' rx='6' fill='#d5d9e0'/>"
            for y, w in zip(range(245, 460, 26), (370, 352, 361, 240, 372, 340, 365, 190, 350))
        )
        + "</svg>"
    )
    return "data:image/svg+xml," + svg.replace("#", "%23").replace("<", "%3C").replace(">", "%3E")


def icon(hue):
    return f"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 20 20'%3E%3Crect width='20' height='20' fill='hsl({hue} 60%25 45%25)'/%3E%3C/svg%3E"


SITES = [
    ("Highland Cows: A Field Guide", "hillfarm.example", 30),
    ("Lough News: Harbor Reopens", "loughnews.example", 170),
    ("The Perfect Cup at Home", "beanbook.example", 345),
    ("Why Cats Stare at You", "whiskers.example", 265),
]


def state(**changes):
    tabs = [
        {"id": i + 1, "title": t, "host": h, "icon": icon(hue), "isPrivate": False, "active": i == 0}
        for i, (t, h, hue) in enumerate(SITES)
    ]
    tabs.append({"id": 9, "title": "", "host": "", "icon": "", "isPrivate": True, "active": False})
    return {
        "tabs": tabs,
        "isPrivate": False,
        "safeTop": 43,
        "host": "hillfarm.example",
        "isWebsite": True,
        "canGoForward": False,
        "bookmarked": True,
        "identity": "phone",
        "secure": True,
        "blocksAds": True,
        "blocked": "14",
        "colors": {},
    } | changes


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def main():
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=str(PAGE)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("CHROME"))
        page = browser.new_context(viewport=SIZE, device_scale_factor=2.5, has_touch=True, is_mobile=True).new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.add_init_script(STUB)
        page.goto(f"http://127.0.0.1:{server.server_port}/phone.html")

        def show(view, **changes):
            page.evaluate("([v, s]) => { sent.length = 0; phone.show(v, s); }", [view, state(**changes)])
            for i, (title, _, hue) in enumerate(SITES):
                page.evaluate("([i, u]) => phone.picture(i, u)", [i + 1, shot(hue, title.split(":")[0])])
            page.wait_for_timeout(350)  # the animations

        def sent():
            return page.evaluate("sent.splice(0)")

        def cards():
            return page.locator(".tab").count()

        def picture(name):
            if OUT:
                OUT.mkdir(parents=True, exist_ok=True)
                page.evaluate("""() => { const n = document.createElement('div'); n.id = 'notch'; n.style.cssText =
                  'position:fixed;z-index:9;left:124px;top:0;width:166px;height:27px;background:#000;border-radius:0 0 11px 11px'; document.body.append(n); }""")
                page.wait_for_timeout(300)
                page.screenshot(path=str(OUT / f"{name}.png"))
                page.evaluate("document.querySelector('#notch').remove()")

        def swipe(selector, dx):
            box = page.locator(selector).first.bounding_box()
            x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
            page.mouse.move(x, y)
            page.mouse.down()
            for step in range(1, 6):
                page.mouse.move(x + dx * step / 5, y)
            page.mouse.up()

        assert sent() == [["ready"]]
        # Nothing nearer to the notch than 16 units.
        show("tabs")
        assert page.locator("#kinds").bounding_box()["y"] >= 43
        assert cards() == 4 and page.locator("#normal").inner_text() == "4 Tabs"
        picture("tabs")
        page.locator(".tab .open").nth(1).tap()
        assert sent() == [["select", 2]]

        # Undo: the browser hears nothing.
        page.locator(".tab .close").nth(2).tap()
        assert cards() == 3
        picture("tab-closed")
        page.locator("#undo").tap()
        assert cards() == 4
        page.wait_for_timeout(4300)
        assert sent() == []
        # No Undo: it hears it once, after 4 s.
        swipe(".tab", 120)
        assert cards() == 3 and sent() == []
        page.wait_for_timeout(4300)
        assert sent() == [["close", [1]]]
        # A short move is neither a swipe nor a tap.
        show("tabs")
        swipe(".tab", 40)
        assert cards() == 4 and sent() == []  # tab 1 refused to close and is back
        # A second one closes the first for good.
        page.locator(".tab .close").nth(0).tap()
        page.locator(".tab .close").nth(0).tap()
        assert sent() == [["close", [1]]] and cards() == 2
        page.locator("#undo").tap()

        # All of them, and back.
        page.reload()
        show("tabs")
        page.locator("#closeAll").tap()
        assert cards() == 0 and page.locator("#toast span").inner_text() == "4 Tabs Closed"
        picture("all-closed")
        page.locator("#undo").tap()
        assert cards() == 4 and sent() == []
        page.locator("#closeAll").tap()
        page.locator("#new").tap()  # leaves the tabs: no waiting
        assert sent() == [["close", [1, 2, 3, 4]], ["command", "newTab"]]

        page.reload()
        show("tabs")
        page.locator("#find").tap()
        page.keyboard.type("cats")
        assert cards() == 1
        picture("search")
        page.keyboard.type("x")
        assert cards() == 0 and page.locator("#empty b").inner_text() == "No Tabs Found"
        page.locator("#endSearch").tap()
        assert cards() == 4
        page.locator("#private").tap()
        assert cards() == 1 and page.locator(".tab .title").inner_text() == "Private Tab"
        page.locator("#new").tap()
        assert sent() == [["command", "newPrivateTab"]]

        show("menu")
        picture("menu")
        assert page.locator("[data-command=forward]").is_disabled()
        page.locator("#identityRow").tap()
        assert page.locator("[data-identity=phone]").get_attribute("aria-checked") == "true"
        page.locator("[data-identity=desktop]").tap()
        assert sent() == [["identity", "desktop"]]
        show("menu")
        page.locator("[data-command=history]").tap()
        assert sent() == [["command", "history"]]
        page.touchscreen.tap(200, 100)
        assert sent() == [["hide"]]
        show("menu", isWebsite=False)
        assert page.locator("[data-command=translate]").is_disabled()

        show("shield")
        picture("shield")
        assert page.locator("#blocked").inner_text() == "14 ads and trackers blocked on this page"
        page.locator("#blockAds").tap()
        assert sent() == [["blockAds", False]]
        page.evaluate("s => phone.update(s)", state(blocksAds=False, blocked=""))
        assert page.locator("#blockAds").get_attribute("aria-checked") == "false"

        # Another theme is chosen while the sheet is shown.
        page.evaluate("s => phone.update(s)", state(colors={"bar": "#EEE8D5", "on": "#073642", "on-accent": "#FFFFFF"}))
        assert page.evaluate("getComputedStyle(document.body).color") == "rgb(7, 54, 66)"

        # Every target is big enough for a finger.
        for view in ("tabs", "menu", "shield"):
            show(view)
            small = page.evaluate("""() => [...document.querySelectorAll('button')].filter(b => b.offsetParent)
                .map(b => [b.id || b.className || b.textContent, b.offsetWidth, b.offsetHeight]).filter(([, w, h]) => w < 44 || h < 40)""")
            assert not small, small
        # A title is text, never markup.
        bad = state()
        bad["tabs"][0]["title"] = "<img src=x onerror=sent.push('bad')>"
        page.evaluate("s => phone.show('tabs', s)", bad)
        page.wait_for_timeout(100)
        assert "bad" not in json.dumps(sent()) and not errors, errors

        # The start page.
        page.goto(f"http://127.0.0.1:{server.server_port}/start.html")
        assert sent() == [["ready"]]
        sites = [{"url": f"https://{host}/", "title": host} for _, host, _ in SITES] + [
            {"url": "https://long.example/", "title": "a-very-long-name.example"}
        ]
        pages = [{"url": f"https://{host}/a?b=1&c", "title": title} for title, host, _ in SITES[:3]]
        start = {"isPrivate": False, "colors": {"page": "#101020"}, "sites": sites, "reading": pages}
        page.evaluate("s => start.show(s)", start)
        picture("start")
        assert page.locator("#greeting").inner_text().startswith("Good ")
        assert page.locator("#sites a").count() == 5 and page.locator("#reading a").count() == 3
        assert page.locator("#reading a").first.get_attribute("href") == pages[0]["url"]
        assert page.evaluate("getComputedStyle(document.body).backgroundColor") == "rgb(16, 16, 32)"
        assert page.evaluate("document.documentElement.scrollWidth") == SIZE["width"]
        assert page.locator("#reading h2").inner_text() == "Recently Viewed"
        # A finger that holds an entry: a sheet with Remove, and the entry is gone at once
        sent()
        for where, message, entries, left in ("#reading", "forget", pages, 2), ("#sites", "hide", sites, 4):
            page.locator(f"{where} a").first.click(button="right")  # contextmenu, as a finger that holds
            assert page.locator("#sheet").is_visible() and page.locator("#remove").inner_text() == "Remove"
            picture(f"start-remove-{message}")
            page.locator("#remove").click()
            assert sent() == [[message, entries[0]["url"]]], message
            assert not page.locator("#sheet").is_visible() and page.locator(f"{where} a").count() == left
        page.locator("#greeting").click(button="right")  # elsewhere: no sheet
        assert not page.locator("#sheet").is_visible()
        page.evaluate("s => start.show(s)", start | {"isPrivate": True, "sites": [], "reading": []})
        assert page.locator("#greeting").inner_text() == "Private Tab" and not page.locator("#reading").is_visible()
        assert not errors, errors
        browser.close()
    print("ok")


main()
