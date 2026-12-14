#!/usr/bin/env python3
"""Cross-builds our Helium for the Jolla Phone (x86_64 PC -> arm64) in Docker.

  uv run --no-project build.py image      the build container, from Helium's own Dockerfile
  uv run --no-project build.py prepare    fetch and check the sources, apply Helium's patches
  uv run --no-project build.py patch      put our patches/ on top (skipped when already there)
  uv run --no-project build.py export     write the commits made in the source tree to patches/
  uv run --no-project build.py compile    start the build detached; runs on after logout
  uv run --no-project build.py status     how far it is
  uv run --no-project build.py pack NAME  stripped copy and symbols in dist/NAME

Helium's scripts (helium-linux/scripts/shared.sh) do the fetching, checking and
patching. Everything stays on the host disk, so a second build is incremental.
To edit the sources: `build.py git ...` is git on the source tree, one commit per patch.
"""

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HELIUM = "0.23.1.1"  # tag of imputnet/helium-linux
# What the tag named when it was taken: a tag can be moved, a commit cannot. Its submodules are fixed by it.
HELIUM_COMMIT = "9949b8b0e65b0e1d649b388e3b66e9fae335a22e"
ROOT = Path(__file__).resolve().parent
REPO = ROOT / "helium-linux"
SRC = REPO / "build/src"
OUT = SRC / "out/Default"
IMAGE = "helium-jolla-build"
JOB = "helium-jolla-compile"
# The machine is shared: 12 of 16 threads (compiler, linker and siso all count the
# threads they may use), lowest priority, and memory beyond 24 GB goes to swap.
LIMITS = ["--cpuset-cpus", "0-11", "--cpu-shares", "64", "--memory", "24g", "--memory-swap", "44g"]
GIT = ["git", "--git-dir", str(ROOT / "tree.git"), "--work-tree", str(SRC)]
BASE = f"helium-{HELIUM}"
PATCHES = ROOT / "patches"
# Ours, after Helium's. No printers on the phone: without CUPS its libraries and theirs (GnuTLS, Kerberos, Avahi)
# stay out of the package. A page can still be printed into a PDF file.
ARGS = ["use_cups=false"]


def run(*cmd, **kw):
    print("+", *cmd, flush=True)
    return subprocess.run([str(c) for c in cmd], check=True, **kw)


def tree(*args, **kw):
    """git on the source tree; runs inside it because git apply works from the current folder"""
    return run(*GIT, *args, cwd=SRC, **kw)


def container(script, *extra):
    """Runs a piece of shell in the build container with Helium's functions loaded."""
    run(
        "docker",
        "run",
        *extra,
        *LIMITS,
        "-u",
        f"{os.getuid()}:{os.getgid()}",
        "-e",
        "ARCH=arm64",
        "-v",
        f"{REPO}:/repo",
        IMAGE,
        "nice",
        "-n",
        "19",
        "ionice",
        "-c",
        "3",
        "bash",
        "-euo",
        "pipefail",
        "-c",
        f". /repo/scripts/shared.sh; setup_environment; {script}",
    )


def image():
    if not REPO.exists():
        run(
            "git",
            "clone",
            "--branch",
            HELIUM,
            "--recurse-submodules",
            "https://github.com/imputnet/helium-linux.git",
            REPO,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0"},
        )
    found = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=REPO, capture_output=True, text=True, check=True
    ).stdout.strip()
    if found != HELIUM_COMMIT:
        sys.exit(f"{REPO} is at {found}, and {HELIUM} was {HELIUM_COMMIT}: look at what changed before building it")
    run(
        "docker",
        "build",
        "-t",
        IMAGE,
        "-f",
        REPO / "docker/build.Dockerfile",
        "--build-arg",
        f"UID={os.getuid()}",
        "--build-arg",
        f"GID={os.getgid()}",
        REPO / "docker",
    )


def prepare():
    # the same steps as Helium's CI, with its published profile for arm64 (PGO)
    container(
        "fetch_sources false true; apply_patches; apply_domsub; helium_substitution; helium_apply_translations;"
        "helium_version; helium_resources; fetch_pgo_profile true; write_gn_args; gn_gen",
        "--rm",
    )
    if not (ROOT / "tree.git").exists():
        tree("init", "-q", "-b", "jolla")
        tree("config", "gc.auto", "0")
        for key in ("user.name", "user.email"):  # the same as in this repository
            tree(
                "config",
                key,
                subprocess.run(
                    ["git", "config", key], cwd=ROOT, capture_output=True, text=True, check=True
                ).stdout.strip(),
            )
        tree("add", "-f", "--", ".", ":!out")
        tree("commit", "-q", "-m", BASE)
        tree("tag", BASE)


def format_patch(*args, **kw):
    return tree("format-patch", "-N", "--zero-commit", "--no-signature", "--no-stat", *args, BASE, **kw)


def export():
    PATCHES.mkdir(exist_ok=True)
    out = format_patch("-o", PATCHES, capture_output=True, text=True).stdout
    written = {Path(line).name for line in out.splitlines()}
    for old in sorted(PATCHES.glob("*.patch")):
        if old.name not in written:  # nothing is deleted here: that is for a person, by name
            print("no longer in the source tree:", old)


def patch():
    files = sorted(PATCHES.glob("*.patch"))
    # split(): git puts blank lines between patches on stdout
    if format_patch("--stdout", capture_output=True).stdout.split() == b" ".join(p.read_bytes() for p in files).split():
        return print("patches/ is already in the tree")
    tree("diff", "--quiet", "HEAD")  # stops here when there are edits that are not committed
    # a new branch: the commits of the old one stay
    tree("checkout", "-q", "-b", time.strftime("jolla-%Y%m%d-%H%M%S"), BASE)
    if files:
        tree("am", "-q", *files)


def compile_():
    subprocess.run(["docker", "rm", JOB], check=False, capture_output=True)  # fails, as it should, while one is running
    args = (OUT / "args.gn").read_text()  # written by prepare
    if missing := [arg for arg in ARGS if arg not in args.splitlines()]:
        (OUT / "args.gn").write_text(args.rstrip("\n") + "\n" + "\n".join(missing) + "\n")
    container("gn_gen; build", "-d", "--name", JOB)


def status():
    run("docker", "ps", "-a", "--filter", f"name={JOB}", "--format", "{{.Status}}")
    log = subprocess.run(["docker", "logs", "--tail", "1", JOB], check=False, capture_output=True, text=True)
    print((log.stdout + log.stderr).replace("\r", "\n")[-1500:])


def pack(name):
    """The files of Helium's tarball. strip = symbols go to helium.sym (address and name of every function)."""
    dest = ROOT / "dist" / name
    if (dest.parent / f"{name}.tar.gz").exists():
        sys.exit(f"{dest} exists: take another name")
    state = subprocess.run(
        ["docker", "inspect", "-f", "{{.State.Status}} {{.State.ExitCode}}", JOB],
        check=False,
        capture_output=True,
        text=True,
    ).stdout.strip()
    if state not in ("", "exited 0"):  # or the browser of the build before would be packed
        sys.exit(f"the build is not done: {state}")
    (dest / "locales").mkdir(parents=True, exist_ok=True)
    for item in (REPO / "package/runtime-files.txt").read_text().split():
        if item in ("chromedriver", "libqt5_shim.so", "libqt6_shim.so"):
            continue  # no use on the phone
        if item in ("xdg-mime", "xdg-settings"):
            continue  # Chromium no longer makes them, Helium's own tarball lacks them too
        if (OUT / item).is_dir():
            shutil.copytree(OUT / item, dest / item, dirs_exist_ok=True)
        else:
            shutil.copy2(OUT / item, dest / item)
    for pak in (OUT / "locales").glob("*.pak"):
        shutil.copy2(pak, dest / "locales")
    llvm = "/repo/build/src/third_party/llvm-build/Release+Asserts/bin"
    shown = subprocess.run(
        [
            "docker",
            "run",
            "--rm",
            "-v",
            f"{REPO}:/repo:ro",
            IMAGE,
            f"{llvm}/llvm-nm",
            "--defined-only",
            "/repo/build/src/out/Default/helium",
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    (dest.parent / f"{name}.sym").write_text(shown)
    binaries = [
        f"/d/{p.relative_to(dest)}" for p in dest.rglob("*") if p.is_file() and p.open("rb").read(4) == b"\x7fELF"
    ]
    run(
        "docker",
        "run",
        "--rm",
        "-u",
        f"{os.getuid()}:{os.getgid()}",
        "-v",
        f"{REPO}:/repo:ro",
        "-v",
        f"{dest}:/d",
        IMAGE,
        f"{llvm}/llvm-strip",
        "--strip-unneeded",
        *binaries,
    )
    run("tar", "-C", dest.parent, "-czf", dest.parent / f"{name}.tar.gz", name)  # gzip: the phone has no xz
    run("du", "-sh", dest, dest.parent / f"{name}.tar.gz")


if __name__ == "__main__":
    steps = {
        "image": image,
        "prepare": prepare,
        "patch": patch,
        "export": export,
        "compile": compile_,
        "status": status,
        "pack": pack,
        "git": tree,
    }
    if len(sys.argv) < 2 or sys.argv[1] not in steps:
        sys.exit(__doc__)
    steps[sys.argv[1]](*sys.argv[2:])
