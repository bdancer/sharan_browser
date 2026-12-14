#!/usr/bin/env python3
"""Scrolls on the phone and measures how well the page follows the finger.

  uv run --no-project --with numpy test/scroll.py PHONE FOLDER NAME [browser arguments]
  uv run --no-project --with numpy test/scroll.py NAME          only the numbers of an earlier run

PHONE as in ssh, FOLDER an unpacked build on it (with helium.sh), NAME for dist/scroll/NAME.json.

A program on the phone (scroll_on_phone.py) writes the reports of a finger into the touch screen's
device, at the rate and with the irregularities of the real one. The way from there to the screen is
the real one: home screen, relay, browser. It is written down when each report went in, when each
frame was handed over, which of them were shown, and where the page was in each.

The phone has to be unlocked and lying still. Nothing starts if a finger is on it or a browser runs.
"""

import json
import math
import subprocess
import sys
from itertools import pairwise
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "dist" / "scroll"
REFRESH = 11.061  # ms: the phone's display shows 90.4 pictures a second
SCALE = 2.5  # pixels in a unit
TAU = 499.5  # ms: a glide loses 0.2 % of its speed each ms, as on an iPhone


def load(path):
    """Each swipe, with ms since the finger came down and units."""
    data = json.loads(Path(path).read_text())
    log = data["relay"]  # time in ns, 1 if from the compositor, object, message, words, interface, time when done
    surface = next(m[2] for m in log if m[1] == 0 and m[5] == "wl_surface" and m[3] == 1)
    handed, back, buffer = [], [], None
    for m in log:
        if m[1] == 0 and m[2] == surface and m[3] == 1:  # attach
            buffer = m[4][0] & 0xFFFFFFFF
        elif m[1] == 0 and m[2] == surface and m[3] == 6 and buffer:  # commit
            handed.append((m[6] / 1e6, buffer))
            buffer = None
        elif m[1] == 1 and m[2] >= 0xFF000000 and m[3] == 0:  # wl_buffer.release
            back.append((m[0] / 1e6, m[2]))
    handed = [(t, next((u for u, b in back if b == buffer and u > t), math.inf)) for t, buffer in handed]
    display = np.array(data["display"], float)[:, :2].mean(1) / 1e6

    for swipe in data["swipes"]:
        start = swipe["finger"][0][0] / 1e6
        up = swipe["lifted"] / 1e6 - start
        offset = swipe["clock"][2] - swipe["clock"][3] / 1e6 - start
        ticks = display[(display > start) & (display < start + up + 1200)] - start
        period = max(np.arange(10.95, 11.2, 0.001), key=lambda p: abs(np.exp(2j * np.pi * ticks / p).mean()))
        phase = np.angle(np.exp(2j * np.pi * ticks / period).mean()) / 2 / np.pi * period
        finger = np.array([y / SCALE for _, y in swipe["finger"]])
        frames = np.array([(t + offset, y) for t, y in swipe["frames"]])
        sign = -1 if finger[-1] > finger[0] else 1  # downwards: in the mirror
        yield {
            "name": swipe["name"],
            "up": up,
            "period": period,
            "phase": phase,
            "finger at": np.array([t / 1e6 - start for t, _ in swipe["finger"]]),
            "finger": sign * (finger[0] - finger),
            "frames at": frames[:, 0],
            "frames": sign * (frames[:, 1] - frames[0, 1]),
            "handed": [(t - start, b - start) for t, b in handed if -60 < t - start < up + 4000],
        }


def shown(swipe):
    """When the screen was drawn and where the page was then, and how many frames never got there.

    The compositor takes a picture at each refresh. It gives a buffer back when it takes the next one, so
    one that comes back before an older one was never shown.
    """
    at, page = swipe["frames at"], swipe["frames"]
    used, pictures = -1, []
    for time, back in swipe["handed"]:
        following = used + 1 < len(at) and 4 < time - at[used + 1] < 14
        used = max(used, used + 1 if following else int(np.abs(at - (time - 8.5)).argmin()))
        pictures.append((time, back, page[used]))
    seen, lost, newest = [], 0, -math.inf
    for time, back, y in pictures:
        if back < newest:
            lost += 0 < time < swipe["up"] + 1200
        else:
            seen.append((back, y))
        if math.isfinite(back):
            newest = max(newest, back)
    ticks, pages = [], []
    for (taken, _), (_, y) in pairwise(seen):
        if not math.isfinite(taken):
            continue
        tick = round((taken - 8.8 - swipe["phase"]) / swipe["period"])
        while ticks and ticks[-1] + 1 < tick:  # the picture stays
            ticks.append(ticks[-1] + 1)
            pages.append(pages[-1])
        if not ticks or tick > ticks[-1]:
            ticks.append(tick)
            pages.append(y)
    count = sum(0 < time < swipe["up"] + 1200 for time, *_ in pictures)
    return np.array(ticks) * swipe["period"] + swipe["phase"] + 8.8, np.array(pages), lost / count


def measure(swipe):
    times, page, lost = shown(swipe)
    finger = lambda t: np.interp(t, swipe["finger at"], swipe["finger"])
    result = {"frames never shown, %": 100 * lost}
    moved = next(t for t, step in zip(times[1:], np.diff(page)) if step and t > 0)
    held = (times >= moved + 2 * REFRESH) & (times <= swipe["up"])
    delay = 0
    if held.sum() > 8:
        # The delay at which the page's way is most like the finger's
        late = lambda ms: finger(times[held] - ms)
        delay = min(np.arange(5, 60, 0.5), key=lambda ms: (page[held] - late(ms)).std())
        wanted = late(delay)
        ratio = np.polyfit(wanted, page[held], 1)[0]
        steps, ideal = np.diff(page[held]), np.diff(wanted)
        result |= {
            "page for 1 of the finger": ratio,
            "behind, ms": delay,
            "uneven steps": (steps - ideal).std(),
            "stood still": int((steps[ideal > 1] == 0).sum()),
        }
    last = swipe["finger at"] > swipe["up"] - 60
    curve = np.polyfit(swipe["finger at"][last] - swipe["up"], swipe["finger"][last], 2)
    speed = curve[1]  # at the lift, in units a ms, from a parabola as the browser does it
    if abs(speed) > 0.15:
        lifted = np.interp(swipe["up"] + delay, times, page)
        after = times > swipe["up"] + (delay or 20) + REFRESH
        shape = lambda tau: np.column_stack([1 - np.exp(-times[after] / tau), np.ones(after.sum())])
        fits = []
        for tau in range(50, 1500, 10):
            factors = np.linalg.lstsq(shape(tau), page[after], rcond=None)[0]
            fits.append((np.abs(page[after] - shape(tau) @ factors).mean(), tau))
        result |= {"finger's speed, units/s": 1000 * speed, "glides": page[-1] - lifted, "should": speed * TAU}
        if result["glides"] > 50:
            result["slows down in, ms"] = min(fits)[1]
    return result


LIMITS = {
    "page for 1 of the finger": (0.95, 1.05),
    "behind, ms": (5, 35),
    "uneven steps": (0, 2.5),
    "stood still": (0, 2),
    "frames never shown, %": (0, 5),
    "slows down in, ms": (420, 580),
}


def check(path):
    wrong, found = [], {}
    for swipe in load(path):
        numbers = measure(swipe)
        print(f"{swipe['name']:8}", "  ".join(f"{name} {value:.4g}" for name, value in numbers.items()))
        for name, value in numbers.items():
            found.setdefault(name, []).append(value)
        if "glides" in numbers:
            found.setdefault("glide by the formula", []).append(numbers["glides"] / numbers["should"])
    # The middle of all swipes: one that the phone was busy in does not count.
    for name, (least, most) in (LIMITS | {"glide by the formula": (0.8, 1.25)}).items():
        value = float(np.median(found.get(name, [math.nan])))
        ok = least <= value <= most
        print(f"{'ok   ' if ok else 'WRONG'} {name}: {value:.4g} ({least} to {most})")
        wrong += [] if ok else [name]
    return wrong


def run(phone, folder, name, *arguments):
    out = OUT / f"{name}.json"
    assert not out.exists(), f"{out} is there"
    ssh = lambda command, data=None: (
        subprocess.run(["ssh", phone, command], input=data, check=True, stdout=subprocess.PIPE).stdout
    )
    for file in "scroll_on_phone.py", "scroll_relay.py":
        ssh(f"cat > {folder}/{file}", (HERE / file).read_bytes())
    there = f"{folder}/scroll.json"
    ssh(
        f"cd {folder} && export XDG_RUNTIME_DIR=/run/user/$(id -u) && LD_LIBRARY_PATH=$PWD/lib PYTHONHOME=$PWD/python python/bin/python3 scroll_on_phone.py $PWD {there} {' '.join(arguments)}"
    )
    OUT.mkdir(parents=True, exist_ok=True)
    out.write_bytes(ssh(f"cat {there} && rm {there} {folder}/scroll_on_phone.py {folder}/scroll_relay.py"))
    return out


if __name__ == "__main__":
    if len(sys.argv) < 2 or len(sys.argv) == 3:
        sys.exit(__doc__)
    if wrong := check(run(*sys.argv[1:]) if len(sys.argv) > 3 else OUT / f"{sys.argv[1]}.json"):
        sys.exit(f"WRONG: {', '.join(wrong)}")
    print("OK")
