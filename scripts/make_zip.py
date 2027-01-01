#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Zip the memstick deployment tree (STORED, no deflate).

  <src>/PSP/GAME/<Game>/**  ->  <out>.zip

The archive keeps the PSP/GAME/<Game>/... prefix, so it can be extracted
straight to the root of a PSP memory stick (or to ux0:pspemu/ on Adrenaline).
Assets (mp3/jpg/png/raw) are already compressed, so entries are stored for
speed.

Usage (run from the project root or pass absolute paths):
  python make_zip.py [--src=DIR] [--out=ZIP]

Defaults: --src=build/memstick  --out=build/memstick.zip
"""
import argparse
import os
import sys
import time
import zipfile


def main():
    ap = argparse.ArgumentParser(
        description="Zip build/memstick (PSP/GAME/<Game>/... prefix kept, STORED).")
    ap.add_argument("--src", default=os.path.join("build", "memstick"),
                    help="memstick root (default: build/memstick)")
    ap.add_argument("--out", default=None,
                    help="output zip (default: <src>.zip, i.e. build/memstick.zip)")
    a = ap.parse_args()

    src = os.path.abspath(a.src)
    out = os.path.abspath(a.out) if a.out else src + ".zip"
    if not os.path.isdir(src):
        print("missing source dir:", src)
        return 1
    if os.path.commonpath([src, out]) == src:
        print("refusing to write the zip inside its own source dir:", out)
        return 1
    files = []
    for dp, dn, fn in os.walk(src):
        for f in fn:
            p = os.path.join(dp, f)
            files.append((p, os.path.relpath(p, src).replace("\\", "/")))
    files.sort()
    os.makedirs(os.path.dirname(out), exist_ok=True)
    t0 = time.time()
    total = 0
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED, allowZip64=True) as z:
        for p, rel in files:
            z.write(p, rel)
            total += os.path.getsize(p)
    print("wrote %s: %d files, %.1f MB, %.1fs"
          % (out, len(files), total / 1048576.0, time.time() - t0))
    return 0


if __name__ == "__main__":
    sys.exit(main())
