"""Parts of phone_window.py: the built-in pages and the questions. `h` has everything that is defined there."""

import json
import struct
import subprocess
import time
import urllib.request
import zlib
from pathlib import Path

from phone_look import SCALE, Picture

GLASS = {
    "id": "glass",
    "panel": "#47ffffff",
    "on": "#ffffff",
    "sub": "#e6ffffff",
    "sheet": "#e61e1e24",
    "line": "#26ffffff",
    "press": "#22ffffff",
    "chip": "#2bffffff",
    "menu": "#f5f6f8",
    "onMenu": "#15181d",
    "bad": "#c8281f",
    "accent": "#ffffff",
    "onAccent": "#1d5fc4",
    "shade": "#f2120e16",
    "page": "",
    "light": "",
}
SETTINGS = (
    "",
    "search",
    "ads",
    "privacy",
    "content",
    "content/media-stream-mic",
    "content/all",
    "content/siteDetails?site=http://127.0.0.1:8000",
    "clearBrowserData",
    "clearOnExit",
    "contactInfo",
    "contactInfo/edit",
    "payments",
    "payments/edit",
    "appearance",
    "languages",
    "languages/add",
    "translate",
    "translate/to",
    "downloads",
    "services",
    "help",
)
# What is wrong on a page at the phone's size: text, places and words.
CHECK = r"""(() => {
  const wrong = [], root = document.documentElement;
  if (root.scrollWidth > innerWidth) wrong.push(`${root.scrollWidth} wide, the screen is ${innerWidth}`);
  const seen = e => e.checkVisibility() && e.getBoundingClientRect().height > 0;
  for (const e of document.querySelectorAll('h1, .card, .button, .field')) {
    const {left, right} = e.getBoundingClientRect();
    if (seen(e) && !e.closest('dialog') && Math.abs(left - (innerWidth - right)) > .6)
      wrong.push(`${left} left and ${innerWidth - right} right of ${e.className} ${e.innerText.slice(0, 20)}`);
  }
  for (const e of document.querySelectorAll('button, a, .row, input')) {
    const {width, height} = (e.closest('label') ?? e).getBoundingClientRect();
    if (seen(e) && (width < 44 || height < 44)) wrong.push(`${width} x ${height} is small for a finger: ${e.ariaLabel ?? e.innerText}`);
  }
  for (const e of document.querySelectorAll('body *')) {
    const own = [...e.childNodes].some(n => n.nodeType === 3 && n.data.trim());
    if (own && seen(e) && parseFloat(getComputedStyle(e).fontSize) < 14) wrong.push(`small text: ${e.innerText}`);
    if (own && seen(e) && e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).display !== 'inline' && !e.closest('.single'))
      wrong.push(`cut off: ${e.innerText}`);
  }
  const words = document.body.innerText.match(/\b(click|hover|ctrl|esc|f\d+|mouse|window|toolbar|desktop|computer|undefined|null|NaN)\b/gi);
  if (words) wrong.push(`words: ${words}`);
  if (document.body.innerText.trim().length < 12) wrong.push('empty');
  return wrong;
})()"""


def png(path, width, height, color):
    """A slope from `color` to black."""
    rows = b"".join(b"\0" + bytes(int(c * (1 - y / height)) for c in color) * width for y in range(height))
    part = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    Path(path).write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + part(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
        + part(b"IDAT", zlib.compress(rows))
        + part(b"IEND", b"")
    )


def tools(h):
    def run(match, code):
        """As h.script(), but waits for promises, and the page believes that a finger was there."""
        answer = h.call(
            match,
            {
                "method": "Runtime.evaluate",
                "params": {"expression": code, "returnByValue": True, "awaitPromise": True, "userGesture": True},
            },
        )
        assert "exceptionDetails" not in answer, (code, answer["exceptionDetails"])
        return answer["result"].get("value")

    def theme(colors):
        value = ["write", h.KEY, f"'{json.dumps(colors)}'"] if colors else ["reset", h.KEY]
        subprocess.run(["dconf", *value], check=True)
        time.sleep(5)

    return run, theme


def fill(h, run, go):
    """What somebody has who uses the browser."""
    go("chrome://bookmarks/")
    run(
        "chrome://bookmarks",
        """(async () => {
      const add = (parentId, title, url) => chrome.bookmarks.create({parentId, title, url});
      const folder = await add('1', 'Recipes');
      await add(folder.id, 'Bread', 'https://example.org/bread');
      await add('1', 'Helium', 'http://127.0.0.1:8000/tag');
      await add('1', 'A Website With a Very Long Name That Does Not Fit Into One Row', 'https://example.com/long');
      await add('2', 'Trains', 'https://example.net/trains');
    })()""",
    )
    go("chrome://settings/contactInfo")
    run(
        "chrome://settings",
        """(async () => {
      for (const key of ['autofill.profile_enabled', 'autofill.credit_card_enabled']) await chrome.settingsPrivate.setPref(key, true);
      const entry = (type, value) => ({type, value});
      await chrome.autofillPrivate.saveAddress({fields: [entry('NAME_FULL', 'Ada Lovelace'), entry('ADDRESS_HOME_COUNTRY', 'US'),
        entry('ADDRESS_HOME_STREET_ADDRESS', '12 Saint James Square'), entry('ADDRESS_HOME_CITY', 'Springfield'),
        entry('ADDRESS_HOME_STATE', 'IL'), entry('ADDRESS_HOME_ZIP', '62701'), entry('EMAIL_ADDRESS', 'ada@example.org')]});
      await chrome.autofillPrivate.saveCreditCard({cardNumber: '4111111111111111', name: 'Ada Lovelace', nickname: '',
        expirationMonth: '08', expirationYear: '2031'});
      chrome.languageSettingsPrivate.enableLanguage('de');
      chrome.languageSettingsPrivate.setEnableTranslationForLanguage('de', false);
      chrome.send('setOriginPermissions', ['http://127.0.0.1:8000', 'media-stream-mic', 'allow']);
    })()""",
    )
    go("http://127.0.0.1:8000/tag")
    run(
        "/tag",
        """(() => { for (const name of ['Film.webm', 'A Report With a Long Name About Something.pdf']) {
      const a = document.createElement('a'); a.href = '/video.webm'; a.download = name; a.click(); } })()""",
    )
    time.sleep(8)


def pages(h):
    """Each built-in page in the theme of the phone, in Glass and in a light one."""
    run, theme = tools(h)
    place = "/tag"

    def go(url):
        nonlocal place
        h.call(place, {"method": "Page.navigate", "params": {"url": url}})
        place = url.split("?")[0].removesuffix("/")
        h.wait(lambda: h.script(place, "document.readyState") == "complete", 60)
        time.sleep(2.5)

    fill(h, run, go)
    wrong = []

    def look(name):
        found = run(place, CHECK)
        wrong.extend(f"{name}: {text}" for text in found)
        print(name, found or "ok", flush=True)
        h.picture(name, 1)

    for path in SETTINGS:
        go(f"chrome://settings/{path}")
        look("settings" + "".join(f"-{part}" for part in path.split("?")[0].split("/") if part))
        if not path:
            run(place, "scrollTo(0, document.body.scrollHeight)")
            h.picture("settings-rest", 2)
    for name, url in (("address-edit", "chrome://settings/contactInfo"), ("card-edit", "chrome://settings/payments")):
        go(url)
        run(place, "document.querySelector('.card .row.single').click()")
        time.sleep(3)
        look(name)
    go("chrome://credits/")
    run(place, "document.querySelector('label.show').click()")
    h.picture("credits", 1)
    for name in "history", "downloads", "bookmarks":
        go(f"chrome://{name}/")
        look(name)
    run(place, "document.querySelector('.more').click()")
    look("bookmarks-more")

    # what is tapped is saved, and the way back
    go("chrome://settings/")
    run(place, "[...document.querySelectorAll('.row')].find(r => r.innerText.startsWith('Search Engine')).click()")
    time.sleep(2)
    assert run(place, "location.pathname") == "/search"
    run(place, "document.querySelectorAll('[role=radio]')[1].click()")
    time.sleep(1)
    chosen = run(place, "document.querySelector('[role=radio][aria-checked=true]').innerText")
    run(place, "document.querySelector('#back').click()")
    time.sleep(2)
    assert run(place, "location.pathname") == "/" and chosen in run(place, "document.body.innerText"), chosen
    run(place, "document.querySelector('.card [role=switch]').click()")
    time.sleep(1)
    assert run(place, "chrome.settingsPrivate.getPref('session.restore_on_startup').then(p => p.value)") == 5
    # Helium's services are off until the user turns them on, and no switch says otherwise
    value = lambda key: run(place, f"chrome.settingsPrivate.getPref('helium.services.{key}').then(p => p.value)")
    switches = lambda: run(place, "[...document.querySelectorAll('[role=switch]')].map(s => s.ariaChecked).join()")
    for on in True, False:
        go("chrome://settings/services")
        assert switches() == ",".join([str(not on).lower()] * 3), switches()
        run(place, "document.querySelector('[role=switch]').click()")
        time.sleep(2)
        assert value("enabled") == on and value("user_consented"), (value("enabled"), value("user_consented"))
        assert switches() == ",".join([str(on).lower()] * 3), switches()
        go("chrome://settings/ads")
        assert switches().endswith(str(on).lower()), switches()  # Update Filter Lists
    go("chrome://history/")
    assert "Show More" not in run(place, "document.body.innerText"), "Show More, and there is nothing more"
    go("chrome://settings/privacy")
    run(place, "[...document.querySelectorAll('.row')].find(r => r.innerText.startsWith('Secure DNS')).click()")
    look("settings-choice")
    go("chrome://settings/contactInfo/edit")
    h.type_("a")  # so that a keyboard is there
    go("chrome://settings/clearBrowserData")
    run(place, "document.querySelector('main > .button').click()")
    h.wait(lambda: not run(place, "document.querySelector('#toast').hidden"), 60)
    h.picture("cleared", 0)
    go("chrome://settings/content/siteDetails?site=http://127.0.0.1:8000")
    run(place, "document.querySelector('main > .button').click()")
    look("settings-delete-site")
    run(place, "[...document.querySelectorAll('dialog button')].find(b => b.innerText === 'Delete').click()")
    h.wait(lambda: not run(place, "document.querySelector('#toast').hidden"), 60)
    go("chrome://history/")
    assert "No History" in run(place, "document.body.innerText")
    look("history-none")

    for name, colors in ("glass", GLASS), ("light", h.LIGHT):
        theme(colors)
        for url in (
            "chrome://settings/",
            "chrome://settings/clearBrowserData",
            "chrome://downloads/",
            "chrome://settings/search",
        ):
            go(url)
            look(f"{name}-{url.removesuffix('/').split('/')[-1]}")
    theme(None)
    assert not wrong, "\n".join(["", *wrong])


def files(h):
    """A website asks for a photo, for files of one kind, for several and for a folder, and says what it got."""
    run, theme = tools(h)
    home = Path.home()
    camera = home / "Pictures/Camera"
    for folder in home / "Documents", home / "Downloads", camera:
        folder.mkdir(parents=True, exist_ok=True)
    for i, color in enumerate([(220, 90, 60), (70, 140, 220), (90, 180, 110), (230, 190, 70), (150, 110, 210)]):
        png(camera / f"photo-{i}.png", *((400, 300) if i % 2 else (300, 500)), color)
    (home / "Documents/Letter.txt").write_text("hello")
    pdf = home / "Downloads/A File With Quite a Long Name That Does Not Fit.pdf"
    pdf.write_bytes(b"%PDF-" + b"0" * 70_000)
    size = lambda path: [
        path.name,
        path.stat().st_size,
        path.stat().st_size,
    ]  # its name, its size and how much could be read
    page, sheet = "/upload-tag", "chrome://phone/"
    run("/tag", "location.href = '/upload-tag'")
    h.wait(lambda: h.script(page, "document.readyState") == "complete")
    time.sleep(3)

    def ask(what):
        run(page, f"window.got = null; document.querySelector('{what}').click()")
        h.wait(
            lambda: h.script(
                sheet, "document.visibilityState == 'visible' && !document.querySelector('#files').hidden"
            ),
            60,
        )
        time.sleep(3)

    tap = lambda what: (run(sheet, f"document.querySelector('{what}').click()"), time.sleep(2))
    names = lambda: run(
        sheet,
        "[...document.querySelectorAll('#fileList [data-id]')].map(b => b.ariaLabel ?? b.querySelector('b').textContent)",
    )
    named = lambda text: (
        run(
            sheet,
            f"[...document.querySelectorAll('#files button')].find(b => b.checkVisibility() && (b.ariaLabel ?? b.innerText).includes('{text}')).click()",
        ),
        time.sleep(2),
    )

    def got(expected):
        h.wait(lambda: run(page, "window.got !== null"), 90)
        assert run(page, "window.got") == expected, run(page, "window.got")
        h.wait(lambda: run(sheet, "document.visibilityState") == "hidden", 60)  # the chooser is gone

    ask("#photo")
    h.picture("files-photos", 2)
    assert names() == [f"photo-{i}.png" for i in (4, 3, 2, 1, 0)], names()
    tap("#photos")  # what is shown already stays
    calls = open("/tmp/bus", "w")  # noqa: SIM115    until the end
    bus = subprocess.Popen(["dbus-monitor", "--session", "type='method_call'"], stdout=calls)
    time.sleep(1)
    run(sheet, "document.querySelector('.camera').click()")  # there is no camera here, but a photo comes
    h.wait(lambda: run(sheet, "document.querySelector('.camera').innerText") == "No Camera", 40)  # as there is none
    bus.kill()
    asked = [call for call in ("member=Show", "member=showViewfinder") if call in Path("/tmp/bus").read_text()]
    assert len(asked) == 2, asked
    h.picture("files-no-camera", 1)
    png(camera / "taken.png", 300, 300, (240, 240, 240))
    tap("#places")
    tap("#photos")
    h.wait(lambda: names()[0] == "taken.png", 20)
    h.picture("files-photo-taken", 1)
    h.click(h.WIDTH // 2, 220)  # a real tap: the second one in the first row, after the camera
    got([size(camera / "taken.png")])
    h.picture("files-one-sent", 2)

    ask("#several")
    for name in "photo-1", "photo-3":
        named(name)
    h.picture("files-several", 1)
    tap("#places")
    h.picture("files-places", 1)
    named("Documents")
    named("Letter")
    h.picture("files-letter", 1)
    tap("#addFiles")
    got([size(camera / "photo-1.png"), size(camera / "photo-3.png"), size(home / "Documents/Letter.txt")])
    h.picture("files-several-sent", 2)

    ask("#pdf")
    named("Documents")
    assert names() == [], names()
    h.picture("files-none", 1)
    tap("#folderBack")
    named("Downloads")
    h.picture("files-pdf", 1)
    named("A File")
    got([size(pdf)])

    ask("#photo")
    tap("#cancelFiles")
    got("canceled")
    ask("#several")
    theme(h.LIGHT)
    h.picture("files-light", 2)
    tap("#cancelFiles")
    got("canceled")
    theme(None)

    run(
        page,
        """(() => { window.got = null; const i = document.createElement('input'); i.type = 'file'; i.webkitdirectory = true;
        i.onchange = () => window.got = [...i.files].map(f => f.webkitRelativePath); i.click(); })()""",
    )
    h.wait(
        lambda: h.script(sheet, "document.visibilityState == 'visible' && !document.querySelector('#files').hidden"), 60
    )
    time.sleep(3)
    named("Documents")
    h.picture("files-folder", 1)
    tap("#addFiles")
    h.picture("files-folder-question", 4)


def held(h):
    """A finger that lies still asks for a menu and drags nothing. The menu itself is not shown: the relay makes
    a part of the window of it, which Sailfish's compositor allows and sway does not."""
    run, _ = tools(h)
    run(
        "/tag",
        """(() => { window.seen = [];
        for (const name of ['dragstart', 'contextmenu']) addEventListener(name, e => { seen.push(name); e.preventDefault(); }, true); })()""",
    )
    things = {
        "link": "<a href=/long-tag>A Link to Another Page</a>",
        "field": "<input value=hello style='font-size:24px'>",
        "picture": "<img width=200 height=150 src='data:image/svg+xml,<svg xmlns=%22http://www.w3.org/2000/svg%22/>' style='background:#48c'>",
        "words": "<b style='font-size:24px'>Wonderful</b>",
    }
    for name, code in things.items():
        run("/tag", f"seen.length = 0; document.body.innerHTML = `<p style='margin:200px 60px'>{code}`")
        time.sleep(2)
        h.finger(90, 215 + h.NOTCH, hold=2)
        assert (seen := run("/tag", "seen.join()")) == "contextmenu", (name, seen)
        print(f"{name}: a menu", flush=True)


def newtab(h):
    """The start page: Recently Viewed, Remove for what a finger holds there, and the switches for both lists."""
    run, _ = tools(h)
    tab = h.wait(lambda: next((t["id"] for t in h.tabs() if "/tag" in t["url"]), None), 60)

    def go(url):
        h.call(tab, {"method": "Page.navigate", "params": {"url": url}})
        h.wait(lambda: h.script(tab, "document.readyState") == "complete", 60)
        time.sleep(3)

    def hrefs(where):
        return run(tab, f"[...document.querySelectorAll('{where} a')].map(a => a.getAttribute('href'))")

    def names():
        return run(tab, "[...document.querySelectorAll('#sites a')].map(a => a.innerText)")

    def hold(where):
        """A finger on the first entry, until the sheet comes."""
        box = f"document.querySelector('{where} a').getBoundingClientRect()"
        x, y = run(tab, f"(r => [r.x + r.width / 2, r.y + r.height / 2])({box})")
        h.finger(round(x), round(y + h.NOTCH), hold=2)
        assert run(tab, "document.querySelector('#sheet').open"), f"no sheet for {where}"

    show = "[...document.querySelectorAll('[role=switch]')].filter(s => s.innerText.startsWith('Show '))"

    def switches():
        return run(tab, show + ".map(s => s.innerText.split('\\n')[0] + '=' + s.ariaChecked).join()")

    def flip():
        go("chrome://settings/")
        run(tab, show + ".forEach(s => s.click())")
        time.sleep(1)

    # two sites, the second with two pages: one place each in both lists
    for url in "http://127.0.0.1:8000/long-tag", "http://localhost:8000/tag", "http://localhost:8000/cover-long-tag":
        go(url)
    go("chrome://newtab/")
    h.wait(lambda: len(hrefs("#reading")) == 2 and len(hrefs("#sites")) == 2, 60)
    assert run(tab, "document.querySelector('#reading h2').innerText") == "Recently Viewed"
    h.picture("newtab", 2)
    # what the browser sends from now on: never what was removed, not even for a moment
    run(tab, "window.shown = []; const show = start.show; start.show = s => { shown.push(s); show(s); }")
    shown = lambda part, key: run(tab, f"shown.flatMap(s => s.{part}.map(e => e.{key}))")

    # Recently Viewed: the page is gone from the history; another page of its site may take its place
    page = hrefs("#reading")[0]
    assert page == "http://localhost:8000/cover-long-tag", hrefs("#reading")
    hold("#reading")
    h.picture("newtab-remove-page", 1)
    run(tab, "document.querySelector('#remove').click()")
    assert page not in hrefs("#reading") and not run(tab, "document.querySelector('#sheet').open")
    h.picture("newtab-page-removed", 3)
    assert page not in shown("reading", "url"), shown("reading", "url")
    go("chrome://history/")
    assert "cover-long-tag" not in run(tab, "document.body.innerHTML"), "the page is still in the history"
    go("chrome://newtab/")
    h.wait(lambda: len(hrefs("#sites")) == 2, 60)
    assert page not in hrefs("#reading"), hrefs("#reading")
    print("Recently Viewed: removed", page, "now", hrefs("#reading"), flush=True)

    # Most Visited: the site is hidden, also when the page is opened again
    site = names()[0]
    hold("#sites")
    h.picture("newtab-remove-site", 1)
    run(tab, "window.shown = []; const show = start.show; start.show = s => { shown.push(s); show(s); }")
    run(tab, "document.querySelector('#remove').click()")
    assert site not in names(), names()
    h.picture("newtab-site-removed", 3)
    assert site not in shown("sites", "title"), shown("sites", "title")
    go("chrome://newtab/")
    h.wait(lambda: len(hrefs("#reading")) > 0, 60)
    time.sleep(3)
    assert site not in names() and len(names()) == 1, names()
    print("Most Visited: hid", site, "now", names(), flush=True)

    # the switches in Settings, on until they are turned off
    go("chrome://settings/")
    assert switches() == "Show Most Visited=true,Show Recently Viewed=true", switches()
    h.picture("settings-new-tab", 1)
    flip()
    assert switches() == "Show Most Visited=false,Show Recently Viewed=false", switches()
    value = lambda key: run(tab, f"chrome.settingsPrivate.getPref('{key}').then(p => p.value)")
    assert value("ntp.shortcust_visible") is False and value("NewTabPage.ModulesVisible") is False
    h.picture("settings-new-tab-off", 1)
    go("chrome://newtab/")
    time.sleep(3)
    assert hrefs("#sites") == [] and run(tab, "document.querySelector('#reading').hidden"), hrefs("#sites")
    h.picture("newtab-lists-off", 1)
    flip()
    go("chrome://newtab/")
    h.wait(lambda: len(hrefs("#reading")) > 0 and len(hrefs("#sites")) == 1, 60)
    print("the switches hide both lists and bring them back", flush=True)


def bar(h):
    """The finger has the whole height of the bar (for the address see phone_window.py), and nothing stays half moved when the shell takes it over."""
    run, _ = tools(h)
    upper, lower = h.HEIGHT - h.BAR_HEIGHT + 3, h.HEIGHT - 4
    hidden = lambda what: h.script("chrome://phone/", f"document.querySelector('#{what}').hidden")
    time.sleep(3)
    h.finger(200, 400)  # no hover of the mouse
    before = Picture()

    def as_before(name, most=1):
        for _ in range(15):
            time.sleep(1)
            if (left := Picture().differs(before)) < most:
                return print(f"{name}: all is as before", flush=True)
        h.picture(f"wrong-{name}", 0)
        raise SystemExit(f"{name}: {left:.1f} of 1000 pixels are not as before")

    # the shell takes the finger over
    h.finger(h.TABS, h.BAR, hold=1, cancel=True)
    assert not any(t["url"] == "chrome://phone/" for t in h.tabs()) or hidden("tabs"), "a canceled tap opened the tabs"
    as_before("button")
    h.finger(120, h.BAR, hold=0.2, cancel=True)  # longer, and it has a menu, see held()
    as_before("address")
    h.finger(200, h.BAR, 260, h.BAR - 4, cancel=True)
    as_before("along the bar")
    h.finger(200, upper, 204, upper - 40, cancel=True)
    as_before("up from the bar")
    h.finger(200, h.BAR + 12, 204, h.BAR - 200)
    as_before("the shell's own swipe")

    # both edges of the bar
    for y, where in (h.BAR, "middle"), (upper, "upper"), (lower, "lower"):
        for what, x in ("shield", h.SHIELD), ("tabs", h.TABS), ("menu", h.MENU):
            h.finger(x, y)
            h.wait(lambda what=what: not hidden(what), 60)
            h.picture(f"{what}-{where}", 2)
            h.press("#grid .open" if what == "tabs" else "#dim")
            as_before(f"{what}, {where} edge")
        h.finger(h.NEW_TAB, y)
        new = h.wait(lambda: next((t for t in h.tabs() if "newtab" in t["url"] or "phone-start" in t["url"]), None), 60)
        h.picture(f"new-{where}", 3)
        urllib.request.urlopen(f"http://127.0.0.1:9333/json/close/{new['id']}").read()
        as_before(f"new tab, {where} edge")

    # a page that is taken over while the bar moves away with it
    run("/tag", "location.href = '/long-tag'")
    h.wait(lambda: h.script("/long-tag", "document.readyState") == "complete")
    time.sleep(5)
    row = lambda: Picture().at(400 * SCALE, (h.HEIGHT - 3) * SCALE)
    with_bar = row()
    h.finger(200, 600, 203, 570, cancel=True)
    time.sleep(3)
    heights = [h.script("/long-tag", "innerHeight")]
    h.finger(200, 600, 203, 300, cancel=True)
    time.sleep(3)
    heights.append(h.script("/long-tag", "innerHeight"))
    h.picture("page-taken", 0)
    full, small = h.HEIGHT, h.HEIGHT - h.BAR_HEIGHT - h.NOTCH
    print(
        "height of the page after a short and a long swipe that were taken over",
        heights,
        "row",
        with_bar,
        row(),
        flush=True,
    )
    assert all(min(abs(height - full), abs(height - small)) <= 1 for height in heights), heights

    # the home screen itself ends: the browser writes its data and ends as well
    subprocess.run(["pkill", "-9", "-x", "sway"], check=True)
    assert (code := h.helium.wait(30)) == 0, f"{code}\n{Path('/tmp/helium.log').read_text()[-3000:]}"
    assert "Fatal Wayland" not in Path("/tmp/helium.log").read_text(), "the relay did not wait for the browser"
    print("it ends with the home screen", flush=True)


def hidden(h):
    """A window that the shell hides rests: its websites are told, and nothing is drawn until it is shown again."""
    run, _ = tools(h)

    def drawn(seconds=6):
        """How often the browser handed a picture to the shell, and how many frames the website made."""
        count = lambda: (h.tell("commits"), int(Path(f"{h.phone}.commits").read_text()))[1]
        before = count(), run("/tag", "frames")
        time.sleep(seconds)
        return count() - before[0], run("/tag", "frames") - before[1]

    # something that moves, drawn by the website and by the browser
    run(
        "/tag",
        """(() => { window.frames = 0; (function tick() { frames++; requestAnimationFrame(tick); })();
        document.body.insertAdjacentHTML('beforeend', `<div style="width:60px;height:60px;background:#c22;animation:turn 1s linear infinite"></div>
        <style>@keyframes turn { to { transform: rotate(1turn); } }</style>`); })()""",
    )
    time.sleep(3)
    seen = drawn()
    assert run("/tag", "document.visibilityState") == "visible" and min(seen) >= 5, seen
    h.tell("hide")
    time.sleep(4)
    assert run("/tag", "document.visibilityState") == "hidden", "the website is not told that it is hidden"
    rest = drawn()
    print("pictures handed over and frames of the website in 6 s: seen", seen, "hidden", rest, flush=True)
    assert max(rest) <= 1, f"hidden, the browser has drawn {rest[0]} times and the website {rest[1]} times"
    h.tell("show")
    time.sleep(4)
    again = drawn()
    assert run("/tag", "document.visibilityState") == "visible" and min(again) >= 5, again
    h.click(h.TABS, h.BAR)  # and the browser's own parts are back
    h.shown("tabs")
    h.picture("shown-again", 2)
    h.click(h.WIDTH // 2, 300)
    # a second window of the same browser in front, as a private one is: the first rests, the second does not
    first = next(t["id"] for t in h.tabs() if t["url"].endswith("/tag"))
    version = json.load(urllib.request.urlopen("http://127.0.0.1:9333/json/version", timeout=60))
    browser = h.websocket.create_connection(version["webSocketDebuggerUrl"], timeout=120)
    browser.send(
        json.dumps(
            {
                "id": 1,
                "method": "Target.createTarget",
                "params": {"url": "http://127.0.0.1:8000/second-tag", "newWindow": True},
            }
        )
    )
    browser.recv()
    browser.close()
    time.sleep(8)
    h.tell("hide first")
    time.sleep(4)
    states = run(first, "document.visibilityState"), run("/second-tag", "document.visibilityState")
    assert states == ("hidden", "visible"), f"the first window is covered by the second: {states}"
    before = run(first, "frames")
    time.sleep(4)
    assert run(first, "frames") - before <= 1, "covered by the browser's second window, the website goes on drawing"


def top(h):
    """Pictures only."""
    bar = 27 + 16 + 20  # the middle of the address
    h.picture("top", 5)
    subprocess.Popen(["wtype", "-s", "4000", "127", "-s", "20000"])  # before the click, see type_()
    time.sleep(1)
    h.click(h.ADDRESS, bar - 28)
    h.picture("top-suggestions", 12)
    h.click(h.WIDTH // 2, 500)
    time.sleep(3)
    h.click(h.TABS, bar + 28)
    h.shown("tabs")


def questions(h):
    """What a website may ask and what is shown when it does not open. Pictures only."""
    run, _theme = tools(h)
    url = "http://127.0.0.1:8000/tag"
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            "rsa:2048",
            "-nodes",
            "-subj",
            "/CN=example.org",
            "-keyout",
            "/tmp/key.pem",
            "-out",
            "/tmp/cert.pem",
        ],
        check=True,
        stderr=subprocess.DEVNULL,
    )
    subprocess.Popen(
        ["openssl", "s_server", "-accept", "8443", "-key", "/tmp/key.pem", "-cert", "/tmp/cert.pem", "-quiet"]
    )

    def go(to):
        tab = next(t for t in h.tabs() if t["type"] == "page" and not t["url"].startswith("chrome://phone"))
        h.call(tab["id"], {"method": "Page.navigate", "params": {"url": to}})
        time.sleep(6)

    def later(code):
        h.script("/tag", f"setTimeout(() => {{ {code} }}, 100)")

    subprocess.Popen(
        ["wtype", "-s", "800", "-k", "Shift_L", "-s", "900000"]
    )  # a keyboard: without one the window is not active
    time.sleep(2)
    for name, code in (
        ("alert", "alert('Your changes were saved.')"),
        ("confirm", "confirm('Delete this message?')"),
        ("prompt", "prompt('What is your name?', 'Ada')"),
    ):
        later(code)
        h.picture(name, 5)
        h.type_("-k", "Escape")
    run("/tag", "(() => { navigator.mediaDevices.getUserMedia({audio: true}) })()")
    h.picture("asks-microphone", 5)
    assert h.pixel(h.WIDTH // 2, 790) != (255, 255, 255), (
        "nobody sees the question for the microphone"
    )  # on the white page
    go("about:blank")
    go(url)
    # what the package has no way to: a no, and no question (helium.sh, FLAGS)
    refused = {
        "location": "new Promise(done => navigator.geolocation.getCurrentPosition(() => done('yes'), e => done(e.code === 1 ? 'no' : e.message)))",
        "camera": "navigator.mediaDevices.getUserMedia({video: true}).then(() => 'yes', e => e.name === 'NotAllowedError' ? 'no' : e.name)",
        "notifications": "Notification.requestPermission().then(answer => answer === 'denied' ? 'no' : answer)",
    }
    for name, code in refused.items():
        assert (answer := run("/tag", code)) == "no", f"{name}: {answer}"
        time.sleep(2)
        assert h.pixel(h.WIDTH // 2, 790) == (255, 255, 255), f"a question for {name}"
    h.click(40, 877)  # the sign at the start of the address
    h.picture("site-info", 4)
    assert h.pixel(h.WIDTH // 2, 790) != (255, 255, 255), "nobody sees the site info"
    h.type_("-k", "Escape")
    fields = {
        "select": "<select id=x><option>Apples<option>Pears<option>Plums</select>",
        "date": "<input id=x type=date>",
        "time": "<input id=x type=time>",
        "color": "<input id=x type=color>",
    }
    for name, code in fields.items():
        run(
            "/tag",
            f"document.body.innerHTML = '<p style=\"margin:200px 30px\">{code}'; document.querySelector('#x').showPicker()",
        )
        h.picture(f"field-{name}", 5)
        go("about:blank")
        go(url)
    run(
        "/tag",
        "(() => { const i = document.createElement('iframe'); i.src = 'mailto:ada@example.org'; document.body.append(i) })()",
    )
    h.picture("other-app", 5)
    go(url)
    go("http://127.0.0.1:8000/secret")
    h.picture("sign-in", 3)
    h.type_("-k", "Escape")
    for name, to in (
        ("no-connection", "http://127.0.0.1:81/"),
        ("no-address", "https://does-not-exist.invalid/"),
        ("certificate", "https://127.0.0.1:8443/"),
    ):
        go(to)
        h.picture(name, 3)
    go(url)
    for name in (
        "network-error/-106",
        "network-error/-118",
        "network-error/-501",
        "crash",
        "kill",
        "hang",
        "credits",
        "extensions",
        "version",
    ):
        urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:9333/json/new?chrome://{name}", method="PUT"))
        h.picture(f"page-{name.replace(chr(47), chr(45))}", 40 if name == "hang" else 8)


def end(h):
    """A media player is on the bus only while there is media, and nothing stays when the window is closed."""

    def players():
        names = subprocess.run(
            [
                "dbus-send",
                "--session",
                "--print-reply",
                "--dest=org.freedesktop.DBus",
                "/",
                "org.freedesktop.DBus.ListNames",
            ],
            check=True,
            capture_output=True,
            text=True,
        ).stdout
        return [name for name in names.split('"') if name.startswith("org.mpris.MediaPlayer2.")]

    def run(code, page="/tag"):
        h.call(page, {"method": "Runtime.evaluate", "params": {"expression": code, "userGesture": True}})

    def play():
        run(
            "window.sound = document.body.appendChild(Object.assign(document.createElement('video'), {src: '/tone.wav'})); sound.play()"
        )
        (name,) = h.wait(players, 60)
        assert name == f"org.mpris.MediaPlayer2.helium.instance{browser.pid}", name
        said = subprocess.run(
            [
                "dbus-send",
                "--session",
                "--print-reply",
                f"--dest={name}",
                "/org/mpris/MediaPlayer2",
                "org.freedesktop.DBus.Properties.GetAll",
                "string:org.mpris.MediaPlayer2",
            ],
            check=True,
            capture_output=True,
            text=True,
        ).stdout
        assert '"Helium"' in said and "hromium" not in said, said

    def ends(how):
        try:
            browser.wait(90)
        except subprocess.TimeoutExpired:
            subprocess.run(["grim", f"/out/still-there-{how.replace(' ', '-')}.png"], check=False)
            raise SystemExit(
                f"{how}: the browser is still there\n{Path('/tmp/helium.log').read_text()[-2000:]}"
            ) from None
        assert not players(), players()
        print(f"{how}: it has ended", flush=True)

    def again():
        nonlocal browser
        browser = h.start("http://127.0.0.1:8000/tag")
        h.wait(lambda: h.script("/tag", "document.readyState") == "complete")
        time.sleep(10)

    closed = lambda: h.sway("[app_id=.*]", "kill")  # as the home screen asks for it
    browser = h.helium
    assert not players(), players()
    play()
    run("sound.pause()")
    time.sleep(5)
    assert players(), "a paused one can go on"
    run("sound.play()")
    h.wait(lambda: not players(), 90)
    print("the player is gone when the sound is over", flush=True)
    play()
    run("location.href = '/long-tag'")
    h.wait(lambda: not players(), 60)
    print("the player is gone with its page", flush=True)
    run("location.href = '/tag'", "/long-tag")
    time.sleep(5)
    play()
    closed()
    ends("closed while it plays")

    again()
    # the tab of the last time is back beside the one that was asked for, until "Keep Tabs" is turned off
    pages = lambda: [t["url"] for t in h.tabs() if t["type"] == "page" and t["url"] != "chrome://phone/"]
    assert len(pages()) == 2, pages()
    h.call("/tag", {"method": "Page.navigate", "params": {"url": "chrome://settings/"}})
    time.sleep(8)
    h.script("chrome://settings", "chrome.settingsPrivate.setPref('session.restore_on_startup', 5)")
    time.sleep(2)
    closed()
    ends("closed with two tabs")

    again()
    assert len(pages()) == 1, pages()
    h.click(h.MENU, h.BAR)
    h.wait(lambda: h.script("chrome://phone/", "!document.querySelector('#menu').hidden"), 60)
    h.press("#menu [data-command=newPrivateTab]")
    time.sleep(15)
    closed()
    ends("closed with private tabs")

    again()
    run("location.href = '/endless.bin'")
    h.wait(lambda: any(Path("/tmp/home/Downloads").glob("*.crdownload")), 60)
    closed()
    ends("closed while something is downloaded")

    again()
    run("onbeforeunload = event => event.preventDefault()")
    h.click(200, 400)
    time.sleep(2)
    closed()
    ends("closed on a page that asks before it is left")

    again()
    play()
    tab = next(tab for tab in h.tabs() if "/tag" in tab["url"])
    urllib.request.urlopen(f"http://127.0.0.1:9333/json/close/{tab['id']}")
    ends("its last tab was closed")
