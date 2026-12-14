"""Stands in for relay/wl-relais.py and runs it, with a log of what passes: [time in ns, direction, object, request or
event, the first words]. Direction 0 is from the browser, 1 from the compositor. SIGUSR1 writes it to $SCROLL_LOG."""

import importlib.util
import json
import os
import signal
import struct
import time

spec = importlib.util.spec_from_file_location(
    "relay", os.path.join(os.path.dirname(os.path.realpath(__file__)), "wl-relais-original.py")
)
relay = importlib.util.module_from_spec(spec)
spec.loader.exec_module(relay)
log, now = [], time.monotonic_ns


def logged(name, direction):
    run = getattr(relay.Session, name)

    def wrapped(self, msg):
        start = now()
        oid, op = struct.unpack_from("<IH", msg, 0)
        words = struct.unpack_from(f"<{min(6, len(msg) // 4 - 2)}i", msg, 8)
        out = run(self, msg)
        log.append((start, direction, oid, op, words, self.nature(oid) if direction == 0 or op else "", now()))
        return out

    setattr(relay.Session, name, wrapped)


logged("requete", 0)
logged("evenement", 1)


def dump(*_):
    with open(os.environ["SCROLL_LOG"] + ".new", "w") as f:
        json.dump(log, f)
    os.rename(f.name, os.environ["SCROLL_LOG"])


signal.signal(signal.SIGUSR1, dump)
if __name__ == "__main__":
    relay.main()
