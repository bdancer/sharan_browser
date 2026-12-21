#!/usr/bin/env python3
"""Everything that is checked on the PC: uv run --no-project test/release.py NAME    NAME as in build.py pack

package.py makes a package only of a build that has passed here (dist/NAME.checked). Four parts run at a time, each
writes dist/NAME.PART.log; it takes about half an hour. Run again, it repeats only the parts that have not passed.
After package.py: test/package.py for the package itself.
"""

import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
PARTS = "--full", "--wide", "--look", "--pages", "--files", "--questions", "--held", "--bar", "--hidden", "--top"
PARTS += "--restart", "--end", "--newtab"
PASSED = "\nrelease.py: passed\n"


def run(script, name, part=""):
    log = HERE.parent / f"dist/{name}.{part.strip('-') or Path(script).stem}.log"
    if log.exists() and log.read_text(errors="replace").endswith(PASSED):
        return True
    with log.open("w") as out:
        code = subprocess.run(
            ["uv", "run", "--no-project", HERE / script, name, *([part] if part else [])],
            check=False,
            stdout=out,
            stderr=subprocess.STDOUT,
        ).returncode
    if code == 0:
        with log.open("a") as out:
            out.write(PASSED)
    print("ok    " if code == 0 else "FAILED", log, flush=True)
    return code == 0


def main(name):
    ok = [run("emulated.py", name)]  # alone: it makes the container that all of them use
    with ThreadPoolExecutor(4) as pool:
        ok += pool.map(lambda part: run("phone_window.py", name, part), ("", *PARTS))
    if not all(ok):
        sys.exit("FAILED")
    (HERE.parent / f"dist/{name}.checked").write_text(time.strftime("%Y-%m-%d %H:%M\n"))
    print("OK: all of it")


main(*sys.argv[1:]) if len(sys.argv) == 2 else sys.exit(__doc__)
