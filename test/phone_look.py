"""Parts of phone_window.py that measure in pictures. `h` has everything that is defined there."""

import json
import subprocess
import time
import urllib.request
from pathlib import Path

SCALE = 2.5
PRIVATE = {"bar": "#221E2E", "page": "#121016", "accent": "#BB9AF7"}  # phone_theme.cc
HINT = (206, 65)  # the middle of it, in units


class Picture:
    """What is on the screen. Places are in pixels."""

    def __init__(self):
        data = subprocess.run(["grim", "-t", "ppm", "-"], check=True, capture_output=True).stdout
        self.width, self.height = (int(value) for value in data.split(maxsplit=4)[1:3])
        self.data = data[len(data) - self.width * self.height * 3 :]

    def at(self, x, y):
        start = (round(y) * self.width + round(x)) * 3
        return tuple(self.data[start : start + 3])

    def differs(self, other, top=0, bottom=None):
        """How many of 1000 pixels are another color than in `other`, from one row to another."""
        rows = slice(top * self.width * 3, (bottom or self.height) * self.width * 3, 3 * 7)
        pairs = [*zip(self.data[rows], other.data[rows])]
        return 1000 * sum(abs(a - b) > 8 for a, b in pairs) / len(pairs)

    def ink(self, left, top, right, bottom):
        """The edges of what is drawn there on one color. A pixel that is half covered counts half."""
        back = self.at(left, top)
        part = [
            [sum(abs(a - b) for a, b in zip(self.at(x, y), back)) for x in range(left, right)]
            for y in range(top, bottom)
        ]
        most = max(map(max, part))
        assert most > 60, f"nothing is drawn in {left, top, right, bottom}"
        part = [[value / most if value / most > 0.1 else 0 for value in row] for row in part]

        def edges(lines):
            full = [max(line) for line in lines]
            first, last = (
                next(i for i in order if full[i]) for order in (range(len(full)), reversed(range(len(full))))
            )
            return first + 1 - full[first], last + full[last]

        (y1, y2), (x1, x2) = edges(part), edges([*zip(*part)])
        return left + x1, top + y1, left + x2, top + y2


def middle(box):
    return (box[0] + box[2]) / 2, (box[1] + box[3]) / 2


def color(text):
    return tuple(int(text[i : i + 2], 16) for i in (1, 3, 5))


def near(a, b, most=3):
    return all(abs(x - y) <= most for x, y in zip(a, b))


def full(h):
    """Into full screen and out of it, by the page, by a swipe down, and that nothing else ends it."""
    page = "/full-long-tag"
    h.script("/tag", f"location.href = '{page}'")
    h.wait(lambda: h.script(page, "document.readyState") == "complete")
    time.sleep(5)
    state = lambda: h.script(page, "[document.fullscreenElement?.localName || '', innerHeight, scrollY].join()")

    def becomes(expected, name):
        for _ in range(30):
            if state().startswith(expected):
                return
            time.sleep(1)
        h.picture(f"wrong-{name}", 0)
        raise SystemExit(f"{name}: the page says {state()} and not {expected}")

    h.script(page, "scrollTo(0, 40)")
    time.sleep(3)
    before, height = Picture(), h.script(page, "innerHeight")
    h.picture("page", 1)
    assert state() == f",{height},40", state()
    colors = {"div": (0x22, 0x44, 0xCC), "canvas": None, "video": None}
    for times in 1, 2:
        for what, color in colors.items():
            for way in "page", "swipe":
                name = f"{what}-{way}-{times}"
                place = h.script(
                    page,
                    f"(r => [r.x + r.width / 2, r.y + r.height / 2])(document.querySelector('{what}').getBoundingClientRect())",
                )
                h.finger(place[0], place[1] + h.NOTCH)
                becomes(f"{what},", name)
                if name == "div-page-1":  # the hint comes once for each website
                    assert near(Picture().at(HINT[0] * SCALE, 48 * SCALE), (0x32, 0x37, 0x4F)), "the hint is missing"
                    h.picture("hint", 0)
                h.picture(name, 4)
                now = Picture()
                now_height = h.script(page, "innerHeight")
                assert abs(now_height - h.HEIGHT) <= 1 and state() == f"{what},{now_height},40", (
                    f"{name}: the page says {state()}"
                )
                if color:
                    for x, y in (20, 5), (HINT[0], 48), (206, 450), (20, 900), (390, 900):
                        assert near(now.at(x * SCALE, y * SCALE), color), (
                            f"{name}: {x, y} is {now.at(x * SCALE, y * SCALE)}"
                        )
                assert now.differs(before) > 300, f"{name}: the page is still there"
                for gesture, finger in {"up": (200, 700, 200, 400), "sideways": (60, 400, 330, 430)}.items():
                    h.finger(*finger)
                    assert state() == f"{what},{now_height},40", (
                        f"{name}: after a swipe {gesture} the page says {state()}"
                    )
                if way == "page" and what == "video":  # a tap there shows Chromium's controls
                    h.script(page, "document.exitFullscreen()")
                elif way == "page":
                    h.finger(200, 450)
                else:
                    h.finger(200, 300, 205, 600)
                becomes(f",{height},40", name)
                for _ in range(20):  # several tests at once make the PC slow
                    time.sleep(1)
                    left = Picture().differs(before)  # beside the notch too
                    if left < 5:
                        break
                else:
                    h.picture(f"wrong-{name}", 0)
                    raise SystemExit(f"{name}: {left:.1f} of 1000 pixels are not as before")
                print(f"{name}: the page is as before", flush=True)

    # the phone is turned: what is in full screen turns too, with its touches, and the page does not
    for transform, corner in (3, (1, 0)), (1, (0, 1)):  # 270: what is drawn turns clockwise
        for first in "screen", "phone":
            place = h.script(
                page,
                "(r => [r.x + r.width / 2, r.y + r.height / 2])(document.querySelector('video').getBoundingClientRect())",
            )
            if first == "phone":
                h.turn(transform)
                assert state() == f",{height},40", f"the page turned: {state()}"
            h.finger(place[0], place[1] + h.NOTCH)
            becomes("video,", "turned")
            if first == "screen":
                h.turn(transform)
            for _ in range(10):
                size = h.script(page, "[innerWidth, innerHeight]")
                if abs(size[0] - h.HEIGHT) <= 1 and abs(size[1] - h.WIDTH) <= 1:
                    break
                time.sleep(1)
            else:
                raise SystemExit(f"turned {transform}, {first} first: the page has {size}")
            h.picture(f"turned-{transform}-{first}-first", 4)
            if first == "screen":  # a swipe down, as it is held: from the upper edge of what is drawn
                h.finger(*((300, 450, 60, 455) if corner[0] else (100, 450, 350, 455)))
                becomes(",", "turned and left")
                h.turn(0)
            else:
                h.turn(0)
                h.picture(f"upright-{transform}", 3)
                h.finger(200, 300, 205, 600)
            becomes(f",{height},", "upright again")
            # the page has been as wide as the phone is high: Chromium finds its place again to a pixel or two
            offset = h.script(page, "scrollY")
            assert abs(offset - 40) < 4, offset
            h.script(page, "scrollTo(0, 40)")
            time.sleep(1)
    time.sleep(3)
    left = Picture().differs(before)
    h.picture("after-turning", 0)
    assert left < 5, f"{left:.1f} of 1000 pixels are not as before"

    # the home screen turns the window, and never says that it is in full screen
    place = h.script(page, "(r => r.y + r.height / 2)(document.querySelector('video').getBoundingClientRect())")
    h.finger(200, place + h.NOTCH)
    becomes("video,", "full before the window turns")
    for mode, size in ("2272x1032", "video,908,412"), ("1032x2272", "video,412,908"):
        h.sway("output", "HEADLESS-1", "mode", mode)
        for _ in range(20):
            time.sleep(1)
            if (
                now := h.script(page, "[document.fullscreenElement?.localName || '', innerWidth, innerHeight].join()")
            ) == size:
                break
        else:
            h.picture("wrong-window-turned", 0)
            raise SystemExit(f"the window turned: {now} and not {size}")
        h.picture(f"window-{mode}", 3)
    h.finger(200, 300, 205, 600)
    becomes(f",{height},", "upright window")
    h.script(page, "scrollTo(0, 40)")

    # a page that uses the swipes itself keeps them, but for those from the top
    h.script(
        page, "document.querySelector('div').addEventListener('touchmove', e => e.preventDefault(), {passive: false})"
    )
    place = h.script(page, "(r => r.y + r.height / 2)(document.querySelector('div').getBoundingClientRect())")
    h.finger(200, place + h.NOTCH)
    becomes("div,", "swipes of the page")
    h.finger(200, 300, 205, 600)
    assert state().startswith("div"), "the swipe was the page's"
    h.finger(200, 60, 205, 400)
    becomes(f",{height},40", "from the top")

    # a website that has the whole height already: nothing changes its size
    page = "/full-cover-long-tag"
    h.script("/full-long-tag", f"location.href = '{page}'")
    h.wait(lambda: h.script(page, "document.readyState") == "complete")
    time.sleep(5)
    h.drag(page, 700, 300)
    time.sleep(5)
    height = h.script(page, "innerHeight")
    assert abs(height - h.HEIGHT) <= 1, height
    h.script(page, "document.querySelector('div').style = 'position:fixed;top:300px;left:0;right:0'")
    for way in "page", "swipe":
        h.finger(200, 350)
        becomes("div,", f"cover-{way}")
        h.picture(f"cover-{way}", 3)
        assert near(Picture().at(20, 2000), colors["div"]), "the website does not know that it is in full screen"
        h.finger(200, 450) if way == "page" else h.finger(200, 300, 205, 600)
        becomes(",", f"cover-{way}")
        time.sleep(3)
        assert not near(Picture().at(20, 2000), colors["div"]), "the website does not know that it has left"


def look(h):
    """The tabs button with its number, the pictures on the cards, and the colors after each switch."""
    wrong = []

    def check(right, text):
        print("ok   " if right else "WRONG", text, flush=True)
        if not right:
            wrong.append(text)

    def sheet(code, private=False):
        """In chrome://phone of the normal or of the private window."""
        target = next(t for t in h.tabs() if t["url"] == "chrome://phone/" and (t["id"] != normal_sheet) == private)
        return h.call(
            target["id"], {"method": "Runtime.evaluate", "params": {"expression": code, "returnByValue": True}}
        )["result"].get("value")

    def show(what, x, private=False):
        h.click(x, h.BAR)
        time.sleep(4)
        h.wait(lambda: not sheet(f"document.querySelector('#{what}').hidden", private), 60)
        time.sleep(1)

    def cards(name, private=False):
        """The mark in the middle of the website is in the middle of its picture, and both edges are in it."""
        box = lambda what: [
            v * SCALE
            for v in sheet(
                f"(r => [r.left, r.top, r.right, r.bottom])(document.querySelector('.tab.on{what}').getBoundingClientRect())",
                private,
            )
        ]
        h.wait(lambda: sheet("!!document.querySelector('.tab.on .shot').style.backgroundImage", private), 60)
        h.picture(name, 2)
        picture, card, shot = Picture(), box(""), box(" .shot")
        margins = [shot[0] - card[0], card[2] - shot[2], card[3] - shot[3]]
        check(max(margins) - min(margins) < 1, f"{name}: margins left, right and bottom {margins}")
        row = [picture.at(x, (shot[1] + shot[3]) / 2) for x in range(round(shot[0]), round(shot[2]))]
        found = {}
        for mark, rgb in {"left": (0, 204, 204), "middle": (204, 0, 204), "right": (204, 204, 0)}.items():
            places = [i for i, at in enumerate(row) if near(at, rgb, 70)]
            found[mark] = (places[0], places[-1] + 1) if places else (0, 0)
        left, centre, right = found.values()
        check(
            left[0] <= 1 and right[1] >= len(row) - 1 and abs(left[1] - (right[1] - right[0])) <= 1.5 and right[1],
            f"{name}: both edges of the website are there, of {len(row)} pixels {found}",
        )
        check(
            abs(sum(centre) / 2 - len(row) / 2) <= 1,
            f"{name}: its middle is {sum(centre) / 2 - len(row) / 2:+.1f} pixels from the picture's",
        )
        check(
            near(picture.at((shot[0] + shot[2]) / 2 + 40, shot[1] + 3), (255, 102, 0), 70),
            f"{name}: the upper edge is there",
        )

    def number(count):
        picture = Picture()
        place = lambda x: [
            round((x - 14) * SCALE),
            round((h.BAR - 14) * SCALE),
            round((x + 14) * SCALE),
            round((h.BAR + 14) * SCALE),
        ]
        square = picture.ink(*place(h.TABS))
        inner = [round(square[0]) + 8, round(square[1]) + 8, round(square[2]) - 8, round(square[3]) - 8]
        digits = picture.ink(*inner)
        off = [a - b for a, b in zip(middle(digits), middle(square))]
        check(
            max(map(abs, off)) <= 0.6,
            f"{count} tabs: the number is {off[0]:+.2f}, {off[1]:+.2f} pixels from the middle of the square",
        )
        plus, dots = (picture.ink(*place(x)) for x in (h.NEW_TAB, h.MENU))
        row = [middle(box) for box in (plus, square, dots)]
        check(
            max(y for _, y in row) - min(y for _, y in row) <= 1 and abs(row[1][0] * 2 - row[0][0] - row[2][0]) <= 1.5,
            f"{count} tabs: the middles of +, square and dots {[(round(x, 1), round(y, 1)) for x, y in row]}",
        )
        return square

    def open_tabs(count, address="about:blank"):
        while sum(t["type"] == "page" and t["url"] != "chrome://phone/" for t in h.tabs()) < count:
            urllib.request.urlopen(
                urllib.request.Request(f"http://127.0.0.1:9333/json/new?{address}", method="PUT"), timeout=120
            ).read()

    # cards
    normal_sheet = None
    h.script("/tag", "location.href = '/marks-tag'")
    h.wait(lambda: h.script("/marks-tag", "document.readyState") == "complete")
    time.sleep(5)
    h.click(h.TABS, h.BAR)
    normal_sheet = h.wait(lambda: next((t["id"] for t in h.tabs() if t["url"] == "chrome://phone/"), None), 60)
    h.wait(lambda: not sheet("document.querySelector('#tabs').hidden"), 60)
    cards("card-one")
    h.click(h.WIDTH // 4, 250)
    time.sleep(4)
    square = number(1)

    # the background of the pressed button
    before = Picture()
    h.mouse.move(h.TABS, h.BAR)
    h.mouse.event(2, h.mouse.LEFT, 1)
    time.sleep(3)
    h.picture("pressed", 0)
    pressed = Picture()
    changed = [
        x
        for x in range(round((h.TABS - 30) * SCALE), round((h.TABS + 30) * SCALE))
        if not near(pressed.at(x, h.BAR * SCALE - 20), before.at(x, h.BAR * SCALE - 20), 2)
    ]
    h.mouse.event(2, h.mouse.LEFT, 0)
    time.sleep(5)
    if changed:
        check(
            abs((changed[0] + changed[-1] + 1) / 2 - middle(square)[0]) <= 1.5,
            f"the pressed background is from {changed[0]} to {changed[-1]}, the square's middle is at {middle(square)[0]}",
        )
    h.click(h.WIDTH // 4, 250)
    time.sleep(4)

    open_tabs(2, "http://127.0.0.1:8000/marks-long-tag")
    time.sleep(8)
    number(2)
    show("tabs", h.TABS)
    cards("card-two")
    h.click(h.WIDTH // 4, 250)
    time.sleep(4)

    # colors: what each part has the first time, and then after each switch
    def colors(private, name):
        """Of everything in the window that is in front."""
        seen = {}
        bar = lambda: {"bar": Picture().at(8, h.BAR * SCALE), "address": Picture().at(60 * SCALE, (h.BAR - 18) * SCALE)}
        page = "(q => Object.fromEntries(q.split(' ').map(s => [s, (c => [c.backgroundColor, c.color, c.boxShadow].join(' '))(getComputedStyle(document.querySelector(s)))])))"
        seen |= bar()
        h.picture(f"{name}-window", 1)
        show("tabs", h.TABS, private)
        for kind in (private, not private, private):
            sheet(f"document.querySelector('#{'private' if kind else 'normal'}').click()", private)
            time.sleep(2)
            of = "private" if kind else "normal"
            now = sheet(page + "('body #tabs #kinds #kinds>[aria-selected=true] #find #new')", private)
            now["beside the notch"] = Picture().at(20, 8)
            if f"cards {of}" in seen and seen[f"cards {of}"] != now:
                check(False, f"{name}: the {of} cards are {now} and were {seen[f'cards {of}']}")
            seen[f"cards {of}"] = now
            h.picture(f"{name}-cards-{of}", 0)
        h.click(h.WIDTH // 4, 250)
        time.sleep(4)
        for what, x in ("menu", h.MENU), ("shield", h.SHIELD):
            if what == "shield" and private:
                continue  # its website has none: the start page
            show(what, x, private)
            seen[what] = sheet(page + f"('#{what} #{what}>.row')", private)
            h.click(h.WIDTH // 2, 100)
            time.sleep(3)
        return seen

    show("tabs", h.TABS)
    h.sway("workspace", "2")  # or the two windows would share the screen
    sheet("document.querySelector('#private').click()")
    sheet("document.querySelector('#new').click()")
    h.wait(lambda: any("phone-start" in t["url"] or "newtab" in t["url"] for t in h.tabs()), 60)
    time.sleep(12)
    first = {}
    windows = {False: "1", True: "2"}
    start = lambda: h.script("newtab", "(c => c.backgroundColor + c.color)(getComputedStyle(document.body))")
    for round_, private in enumerate((True, False, True, False, True)):
        h.sway("workspace", windows[private])
        time.sleep(4)
        of = "private" if private else "normal"
        now = colors(private, f"{round_}-{of}")
        # the sign of a private window: the box with the number of tabs is filled
        box = Picture().at((h.TABS - 8) * SCALE, h.BAR * SCALE)
        check(near(box, color(PRIVATE["accent"])) == private, f"{round_}-{of}: the box of the tabs button is {box}")
        if private:
            now["start page"] = start()
            check(near(now["bar"], color(PRIVATE["bar"])), f"{round_}-{of}: the bar is {now['bar']}")
        was = first.setdefault(private, now)
        check(
            was == now,
            f"{round_}-{of}: the colors are as the first time {'' if was == now else {k: (was[k], now[k]) for k in now if was[k] != now[k]}}",
        )
    check(first[True]["cards private"] == first[False]["cards private"], "private cards are the same in both windows")
    check(first[True]["cards normal"] == first[False]["cards normal"], "normal cards are the same in both windows")

    # the system's theme changes while the private window is in front
    subprocess.run(["dconf", "write", h.KEY, f"'{json.dumps(h.LIGHT)}'"], check=True)
    time.sleep(8)
    now = colors(True, "light-private")
    now["start page"] = start()
    was = first[True] | {"cards normal": now["cards normal"]}
    check(
        was == now,
        f"the private window keeps its colors in a light theme {'' if was == now else {k: (was[k], now[k]) for k in now if was[k] != now[k]}}",
    )
    h.sway("workspace", "1")
    time.sleep(4)
    now = colors(False, "light-normal")
    check(
        now["cards private"] == first[True]["cards private"] and now["cards normal"] != first[False]["cards normal"],
        "the cards in a light theme",
    )
    check(min(now["bar"]) > 200, f"the bar in a light theme is {now['bar']}")
    subprocess.run(["dconf", "reset", h.KEY], check=True)
    time.sleep(8)
    check(colors(False, "dark-normal") == first[False], "the normal window has its first colors again")

    # a card of the private window; numbers
    h.sway("workspace", "2")
    h.script("newtab", "location.href = 'http://127.0.0.1:8000/marks-tag?private'")
    time.sleep(12)
    show("tabs", h.TABS, True)
    cards("card-private", True)
    h.sway("workspace", "1")
    others = 1
    for count in 7, 10, 99:
        open_tabs(count + others)
        time.sleep(6)
        h.picture(f"{count}-tabs", 2)
        number(count)
    assert not wrong, "\n".join(wrong)


def wide(h):
    """The home screen turns the window: it becomes wide and no longer lies beside the notch."""
    page = "/cover-long-tag"
    sizes = lambda: h.script(page, "[innerWidth, innerHeight, parseInt(getComputedStyle(document.body).paddingTop)]")

    def turn(width, height, notch):
        h.sway("output", "HEADLESS-1", "mode", f"{width}x{height}")
        h.mouse.screen = round(width / SCALE), round(height / SCALE)
        expected = [width / SCALE, height / SCALE - h.BAR_HEIGHT, notch]
        for _ in range(30):
            if all(abs(a - b) <= 1 for a, b in zip(sizes(), expected)):
                return
            time.sleep(1)
        h.picture("wrong", 0)
        raise SystemExit(f"the page has {sizes()} and not {expected}")

    def fits(sheet):
        """The whole sheet is in the window, its last row too, without scrolling."""
        found = h.script(
            "chrome://phone/",
            f"""(s => [s.scrollHeight - s.clientHeight, s.getBoundingClientRect().top,
                [...s.querySelectorAll('.row')].pop().getBoundingClientRect().bottom, innerHeight])(
                document.querySelector('#{sheet}'))""",
        )
        assert found[0] <= 1 and found[1] >= 0 and found[2] <= found[3], f"{sheet} does not fit: {found}"

    bar = 1032 / SCALE - 32
    h.script("/tag", f"location.href = '{page}'")
    h.wait(lambda: h.script(page, "document.readyState") == "complete")
    time.sleep(5)
    turn(1032, 2272, 27)
    h.picture("upright", 2)
    before = Picture()
    turn(2272, 1032, 0)
    h.picture("wide", 4)
    picture = Picture()
    for x in 5, 2266:  # the bar reaches both edges, the page the upper one
        assert picture.at(x, 3) == (0xFF, 0xCC, 0), (x, picture.at(x, 3))
        assert picture.at(x, 1027) == picture.at(5, 1027) != (0xFF, 0xCC, 0), (x, picture.at(x, 1027))

    right = 2272 / SCALE
    for name, place in ("tabs", h.WIDTH - h.TABS), ("menu", h.WIDTH - h.MENU), ("shield", h.WIDTH - h.SHIELD):
        h.click(right - place, bar)
        h.shown(name)
        h.picture(name, 2)
        if name == "menu":  # it fits the window sideways, and so does Site Identity, from it
            fits(name)
            h.press("#identityRow")
            h.shown("identity")
            h.picture("identity", 2)
            fits("identity")
        h.press("#grid .open" if name == "tabs" else "#dim")
        time.sleep(4)
    h.script(page, "setTimeout(() => confirm('Leave this page?'), 100)")
    h.picture("dialog")
    h.type_("-k", "Escape")
    time.sleep(2)
    subprocess.Popen(["wtype", "-s", "4000", "127", "-s", "20000"])
    time.sleep(1)
    h.click(200, bar - 28)  # above the address, which takes it
    h.picture("suggestions", 12)
    h.click(right / 2, 60)
    h.picture("left", 3)

    turn(1032, 2272, 27)
    time.sleep(3)
    left = Picture().differs(before)
    h.picture("upright-again", 0)
    assert left < 5, f"{left:.1f} of 1000 pixels are not as before"

    # full screen: nothing is left to turn, whatever the phone says
    page = "/full-long-tag"
    h.script("/cover", f"location.href = '{page}'")
    h.wait(lambda: h.script(page, "document.readyState") == "complete")
    time.sleep(5)
    subprocess.Popen(["wtype", "-s", "120000"])  # only an active window stays in full screen, see type_()
    time.sleep(2)
    full = lambda: h.script(page, "[document.fullscreenElement?.localName || '', innerWidth, innerHeight].join()")
    h.call(
        page,
        {
            "method": "Runtime.evaluate",
            "params": {"expression": "document.querySelector('video').requestFullscreen()", "userGesture": True},
        },
    )
    for turned in True, False, True:
        h.sway("output", "HEADLESS-1", "mode", "2272x1032" if turned else "1032x2272")
        expected = "video,908,412" if turned else "video,412,908"
        for _ in range(20):
            if full() == expected:
                break
            time.sleep(1)
        else:
            h.picture("wrong-full", 0)
            raise SystemExit(f"full screen: {full()} and not {expected}")
        h.picture(f"full-{'wide' if turned else 'upright'}", 3)
    h.script(page, "document.exitFullscreen()")
    h.sway("output", "HEADLESS-1", "mode", "1032x2272")
    h.mouse.screen = round(1032 / SCALE), round(2272 / SCALE)
    time.sleep(5)

    # A website wider than a phone fits its window without a zoom, from the start page on, upright and sideways, as
    # a phone and as a desktop; and the screen it sees is turned as its window is.
    page = "/wide"

    def fits(name, wide):
        for _ in range(30):
            found = h.script(
                page,
                """[document.documentElement.scrollWidth - visualViewport.width, innerWidth > innerHeight,
                    screen.width > screen.height, screen.orientation.type.startsWith('landscape'),
                    matchMedia('(orientation: landscape)').matches]""",
            )
            if found[0] <= 1 and found[1:] == [wide] * 4:
                h.picture(f"fits-{name}", 0)
                return
            time.sleep(1)
        h.picture(f"wrong-{name}", 0)
        raise SystemExit(f"{name}: {found}")

    def held(wide):
        h.sway("output", "HEADLESS-1", "mode", "2272x1032" if wide else "1032x2272")
        h.mouse.screen = (
            (round(2272 / SCALE), round(1032 / SCALE)) if wide else (round(1032 / SCALE), round(2272 / SCALE))
        )

    h.click(h.TABS, h.BAR)
    time.sleep(4)
    h.press("#new")
    time.sleep(6)
    h.call("chrome://newtab", {"method": "Page.navigate", "params": {"url": "http://127.0.0.1:8000/wide"}})
    h.wait(lambda: h.script(page, "document.readyState") == "complete")
    h.sway("--", "floating_maximum_size", "-1", "x", "-1")  # a window wider than the screen, as one turned
    for kind in "phone", "desktop":
        fits(f"{kind}-upright", False)
        held(True)
        fits(f"{kind}-sideways", True)
        held(False)
        fits(f"{kind}-upright-again", False)
        # Sharan's home screen turns the window and leaves the screen upright.
        h.sway("[app_id=.*]", "floating enable, resize set 908 412, move position 0 0")
        fits(f"{kind}-window-turned", True)
        h.sway("[app_id=.*]", "floating disable")
        fits(f"{kind}-window-upright", False)
        if kind == "phone":  # a website for a desktop has a viewport tag as often as not
            h.script(page, "location.href = '/wide-tag'")
            h.wait(lambda: h.script(page, "document.readyState") == "complete")
            h.click(h.MENU, h.BAR)
            h.shown("menu")
            h.press("#identityRow")
            h.shown("identity")
            h.press("[data-identity=desktop]")
            time.sleep(6)
            h.wait(lambda: h.script(page, "document.readyState") == "complete")
            assert "X11" in h.script(page, "navigator.userAgent"), h.script(page, "navigator.userAgent")

    # Sharan's home screen turns the window itself, leaves the screen upright and says how it turned the window: the
    # relay tells the browser that as the screen's turn. The notch is then at a side of the window. A website that
    # asks lies beside it and is told where it is, another one keeps away from it.
    h.click(h.MENU, h.BAR)
    h.shown("menu")
    h.press("#identityRow")
    h.shown("identity")
    h.press("[data-identity=phone]")
    time.sleep(6)
    insets = """(d => (document.body.append(d),
        d.style.cssText = 'padding:env(safe-area-inset-top) env(safe-area-inset-right) 0 env(safe-area-inset-left)',
        [innerWidth, ...['Left', 'Right', 'Top'].map(s => parseInt(getComputedStyle(d)['padding' + s]))]))(
        document.createElement('div'))"""
    h.sway("[app_id=.*]", "floating enable, resize set 908 412, move position 0 0")
    for transform, left in (3, True), (1, False):  # 270: the screen is turned by 90 degrees, the notch at the left
        h.turn(transform)
        for address, covers in ("/cover-long-tag?side", True), ("/tag?side", False):
            h.script(page, f"location.href = '{address}'")
            page = address
            h.wait(lambda at=address: h.script(at, "document.readyState") == "complete")
            notch = 0 if not covers else 27
            expected = [908.8 - (0 if covers else 27), notch if left else 0, 0 if left else notch, 0]
            for _ in range(30):
                found = h.script(page, insets)
                if all(abs(a - b) <= 1 for a, b in zip(found, expected)):
                    break
                time.sleep(1)
            else:
                h.picture(f"wrong-notch-{transform}-{address[1:5]}", 0)
                raise SystemExit(f"turned {transform}, {address}: {found} and not {expected}")
            print(f"turned {transform}, {address}: {found}", flush=True)
    h.turn(0)
    h.sway("[app_id=.*]", "floating disable")


def restart(h):
    """Nothing of how the phone was held is left for the next start, however the last one ended."""
    page = "/tag"
    # as release 11 wrote it when the phone was held sideways
    old = {
        "bottom": 412,
        "left": 10,
        "maximized": True,
        "right": 402,
        "top": 167,
        "work_area_bottom": 412,
        "work_area_left": 0,
        "work_area_right": 908,
        "work_area_top": 0,
    }
    browser = h.helium

    def hold(wide):
        width, height = (2272, 1032) if wide else (1032, 2272)
        h.sway("output", "HEADLESS-1", "mode", f"{width}x{height}")
        h.mouse.screen = round(width / SCALE), round(height / SCALE)
        time.sleep(5)

    def end(how):
        if how == "killed":
            time.sleep(12)  # the profile is written after 10
            browser.kill()
            subprocess.run(["pkill", "-9", "-f", "/build/helium"], check=False)
        else:
            h.sway("[app_id=.*]", "kill")
        browser.wait(90)
        time.sleep(2)

    def start(name):
        nonlocal browser
        browser = h.start("http://127.0.0.1:8000/tag")
        h.wait(lambda: h.script(page, "document.readyState") == "complete")
        time.sleep(12)
        h.mouse.move(2, 2)
        subprocess.run(["grim", f"/out/{name}.png"], check=True)
        size = h.script(page, "[innerWidth, innerHeight].join()")
        print(name, size, flush=True)
        return Picture(), size

    seen = []
    end("closed")
    fresh = {}
    for wide in False, True:
        hold(wide)
        subprocess.run(["rm", "-r", "/tmp/profile"], check=True)
        fresh[wide] = start(f"first-{'wide' if wide else 'upright'}")
        for how in "closed", "killed":
            hold(wide)
            end(how)
            hold(not wide)
            name = f"{'upright' if wide else 'wide'}-after-{how}-{'wide' if wide else 'upright'}"
            picture, size = start(name)
            seen.append((name, not wide, picture, size))
            end("closed")
            hold(wide)
            start("between")
        end("closed")
    hold(False)
    preferences = Path("/tmp/profile/Default/Preferences")
    data = json.loads(preferences.read_text())
    print("the profile holds", data.get("browser", {}).get("window_placement"), flush=True)
    data.setdefault("browser", {})["window_placement"] = old
    preferences.write_text(json.dumps(data))
    seen.append(("upright-after-release-11", False, *start("upright-after-release-11")))
    wrong = []
    for name, wide, picture, size in seen:
        differs = picture.differs(
            fresh[wide][0], bottom=picture.height // 3
        )  # below may be the question to restore the pages
        print(f"{name}: {size}, {differs:.1f} of 1000 pixels are not as at the first start", flush=True)
        if size != fresh[wide][1] or differs > 5:
            wrong.append(name)
    assert not wrong, wrong
