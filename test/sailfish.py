#!/usr/bin/env python3
"""Stands between the browser and sway and makes it answer as Sailfish's shell does.

  sailfish.py RELAY_FOLDER SOCKET COMPOSITOR_SOCKET

It is the relay of the package, so that is tested too, and on top of it:
- every window is "maximized" and "activated"; full screen and the rest are never answered;
- the phone can be turned: "turn 3" in SOCKET.finger, a number as in wl_output.transform. Only the
  browser is told, as by Sailfish's shell;
- there is a finger: after SIGUSR1 it goes the way that is in SOCKET.finger, "x y X Y hold", as fast as
  one does, and lies still at the end for so many seconds. Its number is as high as on the phone, where the kernel counts them.
  With "cancel" after that the shell takes the finger over at the end, as it does for a swipe of its own;
- it has the shell's qt_surface_extension, which sway lacks: "hide" and "show" in SOCKET.finger tell every window
  (with "first" only the one that came first) what
  Sharan Home tells one that nobody sees and one that is back. "commits" writes into SOCKET.commits how often the
  browser has handed over a picture.
"""

import importlib.util
import os
import signal
import struct
import sys
import threading
import time
from pathlib import Path

folder, listen, compositor = sys.argv[1:]
os.environ["WL_RELAIS_SANS_CLAVIER"] = "1"
spec = importlib.util.spec_from_file_location("relay", f"{folder}/wl-relais.py")
relay = importlib.util.module_from_spec(spec)
spec.loader.exec_module(relay)
KNOWN = 0, 1, 2, 3, 13  # destroy, set_parent, set_title, set_app_id, set_minimized
TOUCH, GET_TOUCH, FINGER = 4, 2, 56612
SHELL = 0x7F000002  # the "name" of qt_surface_extension in the registry
COMMIT, MINIMIZED, FULL_SCREEN = 6, 3, 5  # wl_surface.commit; two of QWindow::Visibility
sessions = []
GONE = threading.Lock()  # the compositor has ended


class Session(relay.Session):
    def __init__(self, *sockets):
        super().__init__(*sockets)
        self.output, self.geometry = None, b""
        self.shell, self.extended, self.new, self.commits = None, [], {}, 0
        sessions.append(self)

    def requete(self, message):
        target, size_and_request = struct.unpack_from("<II", message)
        request = size_and_request & 0xFFFF
        if target in self.registres and request == 0 and b"wl_output\0" in message:  # bind
            self.output = struct.unpack_from("<I", message, len(message) - 4)[0]
        if target in self.xdg_fenetres and request not in KNOWN:
            return b""
        if target in self.registres and request == 0 and struct.unpack_from("<I", message, 8)[0] == SHELL:  # bind
            self.shell = struct.unpack_from("<I", message, len(message) - 4)[0]
            return self._fantome(self.shell)
        if target == self.shell:  # get_extended_surface
            surface = struct.unpack_from("<I", message, 8)[0]
            self.extended.append(surface)
            # "hidden" for a window that has drawn nothing yet: it must come all the same. Then it is on the screen
            self.vers_client(relay.message(surface, 0, struct.pack("<i", MINIMIZED)))
            self.new[struct.unpack_from("<I", message, 12)[0]] = surface
            return self._fantome(surface)
        if target in self.extended:  # raise and the like: sway has its own ways
            return b""
        if target in self.surfaces and request == COMMIT:
            self.commits += 1
            if target in self.new:
                self.vers_client(relay.message(self.new.pop(target), 0, struct.pack("<i", FULL_SCREEN)))
        if target in self.sieges and request == GET_TOUCH:  # sway has none
            super().requete(message)
            return self._fantome(struct.unpack_from("<I", message, 8)[0])
        return super().requete(message)

    def evenement(self, message):
        target, size_and_event = struct.unpack_from("<II", message)
        event = size_and_event & 0xFFFF
        if target == self.output and event == 0:
            self.geometry = bytes(message)
        if target in self.xdg_fenetres and event == 0:  # configure
            width, height = struct.unpack_from("<ii", message, 8)
            message = bytearray(relay.message(target, 0, struct.pack("<iiIII", width, height, 8, 1, 4)))
        elif target in self.sieges and event == 0:  # capabilities
            struct.pack_into("<I", message, 8, struct.unpack_from("<I", message, 8)[0] | TOUCH)
        extra = b""
        if target in self.registres and event == 0 and b"wl_seat\0" in message:  # global
            name = struct.pack("<I", SHELL) + relay.chaine("qt_surface_extension") + struct.pack("<I", 1)
            extra = relay.message(target, 0, name)
        return bytes(super().evenement(message)) + extra

    def end_client(self):
        # Here the browser has a second connection, GTK's, which the phone lacks. Asked to end twice, it dies of the
        # second signal before it has written its data: one connection asks, the other waits as long.
        if GONE.acquire(blocking=False):
            super().end_client()
        else:
            threading.Event().wait(5)

    def seen(self, visibility, first=False):
        for surface in self.extended[: 1 if first else None]:
            self.vers_client(relay.message(surface, 0, struct.pack("<i", visibility)))  # onscreen_visibility

    def turn(self, transform):
        self.vers_client(self.geometry[:-4] + struct.pack("<i", transform) + relay.message(self.output, 2))

    def swipe(self, x, y, to_x, to_y, hold, cancel):
        surface, touch = [s for s in self.surfaces_fenetres if s in self.surfaces][-1], min(self.tactiles)

        def send(event, *values):
            now = int(time.monotonic() * 1000) & 0xFFFFFFFF
            words = [now if value == "now" else value for value in values]
            self.vers_client(
                b"".join(
                    relay.message(touch, number, struct.pack(f"<{len(body)}i", *body))
                    for number, body in ((event, words), (3, ()))
                )
            )
            time.sleep(0.02)

        send(0, 1, "now", surface, FINGER, int(x * 256), int(y * 256))
        for step in range(1, 13) if (x, y) != (to_x, to_y) else ():
            send(2, "now", FINGER, *(int((a + (b - a) * step / 12) * 256) for a, b in ((x, to_x), (y, to_y))))
        time.sleep(hold)
        send(4) if cancel else send(1, 2, "now", FINGER)


def finger(*_):
    what = Path(f"{listen}.finger").read_text().split()
    if what[0] in ("hide", "show"):
        for session in sessions:
            session.seen(MINIMIZED if what[0] == "hide" else FULL_SCREEN, what[1:] == ["first"])
        return
    if what[0] == "commits":
        Path(f"{listen}.commits").write_text(str(sum(session.commits for session in sessions)))
        return
    if what[0] == "turn":
        for session in sessions:
            if session.geometry:
                session.turn(int(what[1]))
        return
    way = [*(float(value) for value in what[:5]), "cancel" in what]
    with_window = [s for s in sessions if s.tactiles and any(f in s.surfaces for f in s.surfaces_fenetres)]
    threading.Thread(target=with_window[-1].swipe, args=way).start()


signal.signal(signal.SIGUSR1, finger)
relay.Session = Session
sys.argv = ["wl-relais.py", listen, compositor]
relay.main()
