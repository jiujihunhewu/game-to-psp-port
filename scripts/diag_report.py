#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Summarize a PSP port diagnostic log (diag.err / trace.err).

Recognised lines follow the KimiKiss port convention; missing sections are
simply skipped, so the tool also works on partial logs:

  [psp] boot ... free=5721088 heap_kb=46080
  [render] pool total=... used=... free=... maxfree=...
  [psp] mem t=... arena= used= free= avail= minavail= trims= gcs= objs=
             threads= gfx= vmheap= tex=used/budget(n) rc= pc= bg= bgx= bgf=
             fb= texloads= evicts= oom= pool=used/total(free=,max=)
  [psp] perf t=... frames=... render_avg_us=... render_max_us=...
  [render-prof*] ...
  [audio] stats ...
  [render] rawio win|pack|file ...
  load failed ...

Usage:
  python diag_report.py <diag.err> [--json] [--top N]
"""
import argparse
import json
import re
import sys

RE_BOOT = re.compile(r"^\[psp\] boot\b(.*)$")
RE_POOL = re.compile(r"^\[render\] pool total=(\d+) used=(\d+) free=(\d+) maxfree=(\d+)")
RE_MEM = re.compile(r"^\[psp\] mem t=(\d+)\s+(.*)$")
RE_PERF = re.compile(r"^\[psp\] perf\s+(.*)$")
RE_KV = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)=(-?\d+)")
RE_PROF = re.compile(r"^\[render-prof")
RE_AUDIO_STATS = re.compile(r"^\[audio\] stats\s+(.*)$")
RE_AUDIO_T = re.compile(r"^\[audio\] t\s+(.*)$")
RE_RAWIO_WIN = re.compile(
    r"rawio win k=(\d+) id=(\d+) size=(\d+) hit=(\d) fill=(\d+) fill_us=(\d+) copy=(\d+)")
RE_RAWIO_PACK = re.compile(r"rawio pack k=(\d+) id=(\d+) size=(\d+)")
RE_RAWIO_FILE = re.compile(r"rawio file k=(\d+) id=(\d+) size=(\d+)")
RE_LOADFAIL = re.compile(r"load failed")
RE_OOM = re.compile(r"oom=(\d+)")
RE_TRIM = re.compile(r"\[render\] (trim|emergency gc)")


def mb(v):
    return round(v / 1048576.0, 2)


def parse(path):
    out = {
        "file": path,
        "lines": 0,
        "boot": None,
        "pool": None,
        "mem": None,
        "perf": {"samples": 0, "last": None, "max_render_avg_us": 0,
                 "max_render_max_us": 0, "max_run_avg_us": 0,
                 "slow": []},
        "audio_stats": None,
        "audio_t": None,
        "render_prof": [],
        "rawio": {"win": 0, "win_hit": 0, "win_fill": 0, "win_fill_us": 0,
                  "win_fill_max_us": 0, "pack": 0, "file": 0},
        "load_failed": 0,
        "trim_events": 0,
        "last_oom": None,
    }
    boot_last = None
    perf_rows = []
    with open(path, "rb") as fh:
        for raw in fh:
            out["lines"] += 1
            ln = raw.decode("utf-8", "replace").rstrip("\r\n")
            if not ln:
                continue
            m = RE_BOOT.match(ln)
            if m:
                boot_last = ln
                continue
            m = RE_POOL.match(ln)
            if m:
                out["pool"] = {
                    "total": int(m.group(1)), "used": int(m.group(2)),
                    "free": int(m.group(3)), "maxfree": int(m.group(4)),
                    "total_mb": mb(int(m.group(1))),
                }
                continue
            m = RE_MEM.match(ln)
            if m:
                body = m.group(2)
                # pool=used/total(free=,max=) contains its own free=, keep it separate
                mp = re.search(r"pool=(\d+)/(\d+)\(free=(\d+),max=(\d+)\)", body)
                if mp:
                    body = body.replace(mp.group(0), " ")
                d = {k: int(v) for k, v in RE_KV.findall(body)}
                mt = re.search(r"tex=(\d+)/(\d+)\((\d+)\)", m.group(2))
                if mt:
                    d["tex"] = int(mt.group(1))
                    d["tex_budget"] = int(mt.group(2))
                    d["tex_n"] = int(mt.group(3))
                d["t"] = int(m.group(1))
                if mp:
                    d["pool_used"] = int(mp.group(1))
                    d["pool_total"] = int(mp.group(2))
                    d["pool_free"] = int(mp.group(3))
                    d["pool_maxfree"] = int(mp.group(4))
                out["mem"] = d
                continue
            m = RE_PERF.match(ln)
            if m:
                d = {k: int(v) for k, v in RE_KV.findall(m.group(1))}
                perf_rows.append(d)
                continue
            if RE_PROF.match(ln):
                out["render_prof"].append(ln)
                if len(out["render_prof"]) > 12:
                    out["render_prof"].pop(0)
                continue
            m = RE_AUDIO_STATS.match(ln)
            if m:
                out["audio_stats"] = {k: int(v) for k, v in RE_KV.findall(m.group(1))}
                continue
            m = RE_AUDIO_T.match(ln)
            if m:
                out["audio_t"] = {k: int(v) for k, v in RE_KV.findall(m.group(1))}
                continue
            m = RE_RAWIO_WIN.search(ln)
            if m:
                out["rawio"]["win"] += 1
                hit, fill, fill_us = int(m.group(4)), int(m.group(5)), int(m.group(6))
                if hit:
                    out["rawio"]["win_hit"] += 1
                else:
                    out["rawio"]["win_fill"] += 1
                    out["rawio"]["win_fill_us"] += fill_us
                    out["rawio"]["win_fill_max_us"] = max(out["rawio"]["win_fill_max_us"], fill_us)
                continue
            if RE_RAWIO_PACK.search(ln):
                out["rawio"]["pack"] += 1
                continue
            if RE_RAWIO_FILE.search(ln):
                out["rawio"]["file"] += 1
                continue
            if RE_LOADFAIL.search(ln):
                out["load_failed"] += 1
                continue
            m = RE_OOM.search(ln)
            if m:
                out["last_oom"] = int(m.group(1))
                continue
            if RE_TRIM.search(ln):
                out["trim_events"] += 1

    if boot_last:
        out["boot"] = boot_last
    if perf_rows:
        last = perf_rows[-1]
        out["perf"]["samples"] = len(perf_rows)
        out["perf"]["last"] = last
        out["perf"]["max_render_avg_us"] = max(r.get("render_avg_us", 0) for r in perf_rows)
        out["perf"]["max_render_max_us"] = max(r.get("render_max_us", 0) for r in perf_rows)
        out["perf"]["max_run_avg_us"] = max(r.get("run_avg_us", 0) for r in perf_rows)
        slow = sorted(perf_rows, key=lambda r: r.get("render_max_us", 0), reverse=True)[:5]
        out["perf"]["slow"] = slow
    return out


def print_report(r, top=5):
    print("== %s (%d lines)" % (r["file"], r["lines"]))
    if r["boot"]:
        print("boot :", r["boot"])
    if r["pool"]:
        p = r["pool"]
        print("pool : total=%d (%.2f MB) free=%d maxfree=%d"
              % (p["total"], p["total_mb"], p["free"], p["maxfree"]))
    m = r["mem"]
    if m:
        print("mem  : t=%d  arena=%.2f MB used=%.2f MB free=%.2f MB" % (
            m.get("t", 0), mb(m.get("arena", 0)), mb(m.get("used", 0)), mb(m.get("free", 0))))
        print("       avail=%.2f MB  minavail=%.2f MB  trims=%s gcs=%s oom=%s"
              % (mb(m.get("avail", 0)), mb(m.get("minavail", 0)),
                 m.get("trims"), m.get("gcs"), m.get("oom")))
        print("       objs=%s threads=%s gfx=%s vmheap=%.2f MB"
              % (m.get("objs"), m.get("threads"), m.get("gfx"), mb(m.get("vmheap", 0))))
        if "pool_total" in m:
            print("       pool=%.2f/%.2f MB (free=%.2f max=%.2f)"
                  % (mb(m["pool_used"]), mb(m["pool_total"]), mb(m["pool_free"]), mb(m["pool_maxfree"])))
        print("       tex=%.2f/%.2f MB  rc=%.2f pc=%.2f bg=%.2f bgx=%.2f bgf=%.2f fb=%.2f"
              % (mb(m.get("tex", 0)), mb(m.get("tex_budget", 0)),
                 mb(m.get("rc", 0)), mb(m.get("pc", 0)), mb(m.get("bg", 0)),
                 mb(m.get("bgx", 0)), mb(m.get("bgf", 0)), mb(m.get("fb", 0))))
        print("       texloads=%s evicts=%s" % (m.get("texloads"), m.get("evicts")))
    pf = r["perf"]
    if pf["samples"]:
        last = pf["last"]
        print("perf : samples=%d last render_avg_us=%s render_max_us=%s run_avg_us=%s present_avg_us=%s frames=%s"
              % (pf["samples"], last.get("render_avg_us"), last.get("render_max_us"),
                 last.get("run_avg_us"), last.get("present_avg_us"), last.get("frames")))
        print("       max over run: render_avg_us=%d render_max_us=%d run_avg_us=%d"
              % (pf["max_render_avg_us"], pf["max_render_max_us"], pf["max_run_avg_us"]))
        for row in pf["slow"][:top]:
            print("       slow t=%s frames=%s render_avg_us=%s render_max_us=%s"
                  % (row.get("t"), row.get("frames"), row.get("render_avg_us"), row.get("render_max_us")))
    rw = r["rawio"]
    if rw["win"] or rw["pack"] or rw["file"]:
        avg_fill = (rw["win_fill_us"] / rw["win_fill"]) if rw["win_fill"] else 0
        print("rawio: win=%d (hit=%d fill=%d avg_fill=%.1f ms max_fill=%.1f ms) pack=%d file=%d"
              % (rw["win"], rw["win_hit"], rw["win_fill"], avg_fill / 1000.0,
                 rw["win_fill_max_us"] / 1000.0, rw["pack"], rw["file"]))
    a = r["audio_stats"]
    if a:
        keys = ["chunks", "bgm_frames", "loops", "restarts", "decerr", "storm",
                "voice_frames", "se", "vstarts", "vcloses", "vempty", "pump_max_us",
                "fill_max_us", "bio_waits", "bio_wait_max_us", "bio_read_max_us"]
        print("audio: " + " ".join("%s=%s" % (k, a[k]) for k in keys if k in a))
        extra = [k for k in a if k not in keys]
        if extra:
            print("       " + " ".join("%s=%s" % (k, a[k]) for k in extra[:16]))
    t = r["audio_t"]
    if t:
        keys = ["mix_max_us", "late", "wake_max_us", "vpre_fail", "fill_max_us",
                "decerr", "shift1", "work_avg", "wgt1", "wgt2", "outerr"]
        print("audio-t: " + " ".join("%s=%s" % (k, t[k]) for k in keys if k in t))
    for ln in r["render_prof"][-4:]:
        print("prof :", ln[:300])
    print("issues: load_failed=%d trim_events=%d last_oom=%s"
          % (r["load_failed"], r["trim_events"], r["last_oom"]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("log")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--top", type=int, default=5)
    a = ap.parse_args()
    r = parse(a.log)
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=1))
    else:
        print_report(r, a.top)
    return 0


if __name__ == "__main__":
    sys.exit(main())
