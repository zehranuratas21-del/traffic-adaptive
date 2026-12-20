#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Kosu ozeti: tripinfo.xml istatistikleri (ve istege bagli karar gunlugu).

Kullanim:
  python3 analysis/summarize_run.py results/raw/surge_fixed_s1 results/raw/surge_adaptive_s1
  python3 analysis/summarize_run.py results/raw/surge_adaptive_s1 --decisions decisions.log
"""
import argparse
import json
import statistics
import xml.etree.ElementTree as ET
from pathlib import Path


def pct(v, p):
    v = sorted(v)
    return v[min(len(v) - 1, int(round(p / 100.0 * (len(v) - 1))))]


def stats(run):
    rows = [(float(t.get("duration")), float(t.get("waitingTime")), float(t.get("timeLoss")))
            for t in ET.parse(Path(run) / "tripinfo.xml").getroot().iter("tripinfo")]
    d, w, tl = zip(*rows)
    return {"arac": len(rows), "sure_ort": statistics.mean(d), "bekleme_ort": statistics.mean(w),
            "kayip_ort": statistics.mean(tl), "kayip_medyan": statistics.median(tl), "kayip_p95": pct(tl, 95)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--decisions")
    a = ap.parse_args()
    print("%-26s %6s %9s %11s %10s %9s %8s" % ("kosu", "arac", "sure(sn)", "bekleme(sn)", "kayip(sn)", "medyan", "p95"))
    for r in a.runs:
        s = stats(r)
        print("%-26s %6d %9.1f %11.1f %10.1f %9.1f %8.1f" % (Path(r).name, s["arac"], s["sure_ort"], s["bekleme_ort"],
                                                           s["kayip_ort"], s["kayip_medyan"], s["kayip_p95"]))
    if a.decisions:
        run = Path(a.runs[0])
        start = json.load(open(run / "run_meta.json"))["start_epoch_ms"]
        per = {}
        for line in open(a.decisions, encoding="utf-8", errors="ignore"):
            if "[karar]" not in line:
                continue
            d = json.loads(line.split("[karar]", 1)[1])
            if d["run_id"] != run.name:
                continue
            per.setdefault(d["intersection_id"], []).append(
                "%.0f:%s" % ((d["decided_at_ms"] - start) / 60000.0, d["new_program"].replace("_priority", "")))
        print("\nKarar sayisi ve dakika:program dizisi")
        for j in sorted(per):
            print("  %s (%d karar): %s" % (j, len(per[j]), " ".join(per[j])))


if __name__ == "__main__":
    main()
