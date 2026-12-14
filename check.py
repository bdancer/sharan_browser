#!/usr/bin/env python3
"""Static checks of the changed C++ files in edit/, without building anything.

  uv run --no-project check.py            our scripts (ruff), format and syntax
  uv run --no-project check.py gn         the build files: cycles, missing dependencies
  uv run --no-project check.py tidy       clang-tidy of the system, Chromium's rules, our own files
  uv run --no-project check.py FILE...    only these, given relative to edit/

The files in edit/ are read before those of the tree in helium-linux/build/src,
which is only read. The syntax check needs the headers that a build generates,
so it is complete only after one.
"""

import pathlib
import re
import shlex
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent
EDIT = ROOT / "edit"
TREE = ROOT / "helium-linux/build/src"
OUT = TREE / "out/Default"
CLANG = TREE / "third_party/llvm-build/Release+Asserts/bin/clang++"
FORMAT = TREE / "buildtools/linux64-format/clang-format"
# The flags of a target that sees nearly all of the interface.
FLAGS = OUT / "obj/chrome/browser/ui/views/frame/browser_view.ninja"
BASE = "helium-0.23.1.1"  # the tag of the sources without our patches
# Only for real object files, or written to disk.
DROP = re.compile(r"-fprofile-use|-flto|-fsplit-lto|-fwhole-program|-gsplit-dwarf|-fcrash-diagnostics|-fmodule")


def flags():
    text = FLAGS.read_text()
    words = []
    for name in ("defines", "include_dirs", "cflags", "cflags_cc"):
        words += shlex.split(re.search(rf"^{name} = (.*)$", text, re.MULTILINE)[1].replace("$ ", " "))
    kept, i = [], 0
    while i < len(words):
        pair = words[i] == "-Xclang"
        word = words[i + 1] if pair else words[i]
        if not DROP.match(word) and word not in ("-fno-implicit-module-maps", "-fno-implicit-modules"):
            kept += words[i : i + 1 + pair]
        i += 1 + pair
    return kept


def gn():
    """Runs gn on the tree with the files of edit/ laid over it. The overlay and what gn
    writes exist only in memory and only in a namespace of this process."""
    over = ROOT / "dist/overlay"
    over.mkdir(parents=True, exist_ok=True)
    changed = subprocess.run(
        ["git", "diff", "--name-only", "--diff-filter=AM", BASE], cwd=EDIT, check=True, capture_output=True, text=True
    ).stdout.split()
    script = """set -e
        mount -t tmpfs -o size=4g tmpfs "$2"; mkdir "$2/up" "$2/work" "$2/mnt"
        mount -t overlay overlay -o lowerdir="$1",upperdir="$2/up",workdir="$2/work" "$2/mnt"
        cd "$3"; over=$2; shift 3; cp --parents -t "$over/mnt" "$@"
        cd "$over/mnt"; mkdir -p out/check; cp out/Default/args.gn out/check/args.gn
        export PATH="$PATH:$PWD/third_party/node/linux/node-linux-x64/bin"
        nice -n19 buildtools/linux64/gn gen out/check
        nice -n19 buildtools/linux64/gn check out/check --error-limit=100000"""
    out = subprocess.run(
        ["unshare", "-Urm", "bash", "-c", script, "gn", TREE, over, EDIT, *changed],
        check=False,
        capture_output=True,
        text=True,
    )
    # Chromium's own files have errors of their own.
    ours = [e for e in out.stdout.split("___________________") if "phone" in e]
    print(
        "\n".join(ours) or ("ok" if "ERROR" not in out.stdout.split("Done.")[0] else out.stdout), out.stderr, sep="\n"
    )
    sys.exit(bool(ours) or "Done." not in out.stdout)


def tidy():
    words, kept = flags(), []
    for i, word in enumerate(words):
        # Chromium's own plugins and compiler are not those of the system.
        if (
            word == "-Xclang"
            or (i and words[i - 1] in ("-Xclang", "-mllvm"))
            or word.startswith(("-mllvm", "-Wno-", "-Werror"))
        ):
            continue
        kept.append(word)
    names = subprocess.run(
        ["git", "diff", "--name-only", "--diff-filter=A", "work2...HEAD", "--", "*.cc"],
        cwd=EDIT,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.split()
    resources = next((TREE / "third_party/llvm-build/Release+Asserts/lib/clang").iterdir())
    sys.exit(
        subprocess.run(
            [
                "nice",
                "-n19",
                "clang-tidy",
                "--quiet",
                f"--config-file={TREE}/.clang-tidy",
                "--header-filter=.*/phone.*",
                *[str(EDIT / n) for n in names],
                "--",
                "-I" + str(EDIT),
                *kept,
                "-resource-dir",
                str(resources),
                "-w",
            ],
            check=False,
            cwd=OUT,
        ).returncode
    )


def main():
    if sys.argv[1:] == ["gn"]:
        gn()
    if sys.argv[1:] == ["tidy"]:
        tidy()
    names = (
        sys.argv[1:]
        or subprocess.run(
            ["git", "diff", "--name-only", "--diff-filter=AM", "work2...HEAD"],
            cwd=EDIT,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.split()
    )
    scripts = subprocess.run(["git", "ls-files", "*.py"], cwd=ROOT, check=True, capture_output=True, text=True)
    for way in (["check"], ["format", "--check"]):
        subprocess.run(["uvx", "ruff@0.17.7", *way, *scripts.stdout.split()], cwd=ROOT, check=True)
    common, bad = flags(), 0
    for name in names:
        if not name.endswith((".cc", ".h")):
            continue
        base = subprocess.run(["git", "show", f"work2:{name}"], check=False, cwd=EDIT, capture_output=True)
        if base.returncode:  # A file of ours: all of it. Chromium's own are not reformatted.
            bad += (
                subprocess.run(
                    [FORMAT, "--style=file", "--dry-run", "--Werror", name], check=False, cwd=EDIT
                ).returncode
                != 0
            )
        if name.endswith(".cc"):
            own = ["-DCONTENT_IMPLEMENTATION"] if name.startswith("content/") else []
            done = subprocess.run(
                ["nice", "-n19", CLANG, "-I" + str(EDIT), *common, *own, "-fsyntax-only", EDIT / name],
                check=False,
                cwd=OUT,
            )
            print("ok " if done.returncode == 0 else "BAD", name, flush=True)
            bad += done.returncode != 0
    sys.exit(bad != 0)


main()
