#!/usr/bin/env python3
"""Points the chart images at a release, by tag and by digest.

In the tree every image of this project is `…:dev`, the tag a branch build
pushes for the sandbox. A release rewrites them to `…:<release>@sha256:<digest>`
before the catalog is published: a tag can be moved and a node that pulled it
once keeps its copy (IfNotPresent), a digest names exactly the image that was
built and signed.

    pin-images.py --check-dev                 every project image in the tree is :dev
    pin-images.py --release v0.0.0.0.0.9 [--pin]    rewrite to the release tag (and digest with --pin)
"""
import argparse
import pathlib
import re
import subprocess
import sys

APPS = pathlib.Path(__file__).resolve().parent.parent / "repos/sheeternetes/packages/apps"
IMAGE = re.compile(r"(ghcr\.io/sncfoundation/sheeternetes/[a-z0-9-]+):([A-Za-z0-9._-]+)(@sha256:[0-9a-f]{64})?")


def digest(ref: str) -> str:
    out = subprocess.run(["docker", "buildx", "imagetools", "inspect", ref, "--format", "{{json .Manifest.Digest}}"],
                         capture_output=True, text=True, check=True).stdout.strip().strip('"')
    if not re.fullmatch(r"sha256:[0-9a-f]{64}", out):
        sys.exit(f"no digest for {ref}: {out!r}")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check-dev", action="store_true")
    ap.add_argument("--release")
    ap.add_argument("--pin", action="store_true")
    a = ap.parse_args()
    files = sorted(APPS.glob("*/values.yaml"))
    if a.check_dev:
        bad = [f"{f.parent.name}: {m.group(0)}" for f in files for m in IMAGE.finditer(f.read_text(encoding="utf-8"))
               if m.group(2) != "dev" or m.group(3)]
        if bad:
            print("not :dev: " + ", ".join(bad)); sys.exit(1)
        return
    if not a.release:
        ap.error("--release or --check-dev")
    cache: dict[str, str] = {}

    def sub(m: re.Match) -> str:
        ref = f"{m.group(1)}:{a.release}"
        if a.pin:
            cache.setdefault(ref, digest(ref))
            return f"{ref}@{cache[ref]}"
        return ref

    for f in files:
        text = f.read_text(encoding="utf-8")
        new = IMAGE.sub(sub, text)
        if new != text:
            f.write_text(new, encoding="utf-8")
            print(f"  pinned {f.parent.name}/values.yaml")


if __name__ == "__main__":
    main()
