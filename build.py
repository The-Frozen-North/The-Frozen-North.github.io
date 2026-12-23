"""Builds the whole site into _site/.

    python build.py                       clone or update tfn-module, then build
    python build.py --module ../tfn-module   build from a copy you already have
    python build.py --serve               build, then open a local web server on port 8000
"""
import argparse
import functools
import http.server
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "tools"))
REPO = "https://github.com/The-Frozen-North/tfn-module.git"
# the parts of the module the site needs, which is a much smaller download than all of it
FOLDERS = ["src", "override", "seeded_database", "nwn-base-scripts"]


def git(*args, cwd=None):
    return subprocess.run(["git", *args], cwd=cwd, check=True, stdout=subprocess.PIPE, text=True).stdout.strip()


def fetch_module(ref):
    folder = ROOT / ".cache" / "tfn-module"
    if not (folder / ".git").exists():
        print("Downloading tfn-module")
        folder.parent.mkdir(exist_ok=True)
        # full history, but no file contents until they're needed: the history says who made each area
        git("clone", "--filter=blob:none", "--no-checkout", REPO, str(folder))
        git("sparse-checkout", "set", *FOLDERS, cwd=folder)
    print("Updating tfn-module")
    shallow = git("rev-parse", "--is-shallow-repository", cwd=folder) == "true"
    git("fetch", *(["--unshallow"] if shallow else []), "origin", ref, cwd=folder)
    git("checkout", "--force", "--detach", "FETCH_HEAD", cwd=folder)
    return folder


def main():
    ap = argparse.ArgumentParser(description="Build The Frozen North website")
    ap.add_argument("--module", default=os.environ.get("TFN_MODULE"), help="use this tfn-module folder, don't download it")
    ap.add_argument("--ref", default="HEAD", help="tfn-module branch, tag or commit to download")
    ap.add_argument("--out", default=ROOT / "_site", type=Path)
    ap.add_argument("--serve", action="store_true", help="serve the result on http://localhost:8000")
    args = ap.parse_args()

    started = time.time()
    module = Path(args.module).resolve() if args.module else fetch_module(args.ref)
    if not (module / "src" / "git").is_dir():
        sys.exit(f"{module} doesn't look like tfn-module (there's no src/git folder)")
    try:
        commit = git("rev-parse", "HEAD", cwd=module)
    except (subprocess.CalledProcessError, FileNotFoundError):
        commit = ""

    from render import Site
    Site(module, args.out, commit).build()
    print(f"Done in {time.time() - started:.0f}s: {args.out}")
    if args.serve:
        handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(args.out))
        print("http://localhost:8000")
        http.server.ThreadingHTTPServer(("127.0.0.1", 8000), handler).serve_forever()


if __name__ == "__main__":
    main()
