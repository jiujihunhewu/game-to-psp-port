#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Safely (re)deploy a PSP port to the PPSSPP memstick game dir.

Why this exists: copying the whole 39k-file deploy dir by hand kept getting
interrupted and left the game dir half-populated (no script.bin, no psp.ini)
-> engine exits -> black screen.  This script copies only the small files and
links assets/ as an NTFS junction to build/psp_assets (no big copy).

Usage (from the project root):
  python deploy_ppsspp.py --name KimiKiss
  python deploy_ppsspp.py --name KimiKiss --ppsspp-dir "E:/模拟器/PPSSPP/ppsspp 1.15.3"
  python deploy_ppsspp.py --name KimiKiss --force-ini     # reset psp.ini
  python deploy_ppsspp.py --name KimiKiss --copy-assets   # real copy (slow)

Defaults: --src build/memstick/PSP/GAME/<name>, --assets build/psp_assets,
psp.ini is kept if it already exists (use --force-ini to reset).
"""
import argparse
import glob
import os
import shutil
import sys

DEFAULT_INI = "render=1\nsync=1\nmenu=0\ntrace=0\nprof=0\nload=0\ndiag=1\n"


def find_ppsspp():
    pats = []
    for drv in "CDEFGH":
        pats.append("%s:/*/PPSSPP/*/PPSSPPWindows64.exe" % drv)
        pats.append("%s:/*/*/PPSSPP/*/PPSSPPWindows64.exe" % drv)
    for p in pats:
        hits = sorted(glob.glob(p))
        if hits:
            return os.path.dirname(hits[0])
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", default=None, help="game folder name under PSP/GAME")
    ap.add_argument("--src", default=None, help="memstick game dir (default build/memstick/PSP/GAME/<name>)")
    ap.add_argument("--assets", default=os.path.join("build", "psp_assets"))
    ap.add_argument("--ppsspp-dir", default=None)
    ap.add_argument("--force-ini", action="store_true")
    ap.add_argument("--copy-assets", action="store_true")
    a = ap.parse_args()

    name = a.name
    if not name:
        base = os.path.join("build", "memstick", "PSP", "GAME")
        cands = [d for d in sorted(glob.glob(os.path.join(base, "*"))) if os.path.isdir(d)]
        if len(cands) == 1:
            name = os.path.basename(cands[0])
        else:
            print("pass --name <Game> (found: %s)" % ", ".join(os.path.basename(c) for c in cands))
            return 2
    src = a.src or os.path.join("build", "memstick", "PSP", "GAME", name)
    assets = a.assets

    pp = a.ppsspp_dir or find_ppsspp()
    if not pp or not os.path.isfile(os.path.join(pp, "PPSSPPWindows64.exe")):
        print("PPSSPPWindows64.exe not found; pass --ppsspp-dir")
        return 1
    game = os.path.join(pp, "memstick", "PSP", "GAME", name)
    os.makedirs(game, exist_ok=True)
    print("PPSSPP :", pp)
    print("src    :", os.path.abspath(src))
    print("game   :", game)

    for fname in ("EBOOT.PBP", "README.txt"):
        sp = os.path.join(src, fname)
        if os.path.isfile(sp):
            shutil.copy2(sp, os.path.join(game, fname))
            print("copied :", fname)
        else:
            print("missing:", sp)

    ini = os.path.join(game, "psp.ini")
    if a.force_ini or not os.path.isfile(ini):
        with open(ini, "w", encoding="ascii", newline="\n") as fh:
            fh.write(DEFAULT_INI)
        print("wrote  : psp.ini")
    else:
        print("kept   : psp.ini (use --force-ini to reset)")

    link = os.path.join(game, "assets")
    if os.path.lexists(link):
        isj = getattr(os.path, "isjunction", None)
        if isj is not None and isj(link):
            os.rmdir(link)                      # removes the junction only
        elif os.path.isdir(link) and not os.path.islink(link):
            shutil.rmtree(link)                 # real incomplete copy
        else:
            os.unlink(link)
        print("removed: old assets (stale junction or incomplete copy)")

    if a.copy_assets:
        shutil.copytree(assets, link)
        print("copied : assets (real copy)")
    else:
        import _winapi
        _winapi.CreateJunction(os.path.abspath(assets), link)
        print("linked : assets ->", os.path.abspath(assets))

    for junk in ("k2boot.txt",):
        p = os.path.join(game, junk)
        if os.path.isfile(p):
            os.remove(p)
            print("removed:", junk)

    ok = os.path.isfile(os.path.join(link, "script.bin"))
    print("check  : script.bin reachable ->", ok)
    print("OK" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
