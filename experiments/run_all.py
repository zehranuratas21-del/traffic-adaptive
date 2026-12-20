#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""18 kosuluk deney: senaryo x mod (fixed/adaptive) x seed. Docker ile calisir, yeniden baslatilabilir.

Kullanim (Windows PowerShell, repo kokunden; yalnizca standart kutuphane + docker gerekir):
    python experiments/run_all.py                       # normal, surge, lane_drop x fixed, adaptive x seed 1 2 3
    python experiments/run_all.py --scenarios surge --seeds 1
    python experiments/run_all.py --only-summary        # sadece ozet tablolari yeniden uret

Tamamlanmis kosular (results/raw/<run_id>/run_meta.json + tripinfo.xml) atlanir; --force ile yeniden kosulur.
Ciktilar: results/raw/<run_id>/ (git'e girmez), results/summary/all_modes_runs.csv ve all_modes_by_scenario.csv (git'e girer).
"""
import argparse
import csv
import json
import statistics
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "results" / "raw"
SUMMARY = ROOT / "results" / "summary"
INTERSECTIONS = 3


def run_id(scn, mode, seed):
    return "%s_%s_s%d" % (scn, mode, seed)


def done(rid):
    return (RAW / rid / "run_meta.json").exists() and (RAW / rid / "tripinfo.xml").exists()


def docker(args, **kw):
    return subprocess.run(["docker"] + args, **kw)


def generate(a, scn, seed):
    r = docker(["run", "--rm", "-v", "%s:/work" % ROOT, "--entrypoint", "python", a.image,
                "sumo/make_scenario.py", "config/scenarios/%s.yaml" % scn, "--seed", str(seed)],
               capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit("HATA: rota uretilemedi (%s, seed %d):\n%s%s" % (scn, seed, r.stdout[-800:], r.stderr[-800:]))


def start_decision(a):
    docker(["rm", "-f", "decision"], capture_output=True)
    r = docker(["run", "-d", "--name", "decision", "--network", a.network, "-v", "%s:/work" % ROOT,
                "-e", "INPUT_MODE=%s" % a.input_mode, a.decision_image], capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit("HATA: karar servisi baslamadi:\n" + r.stderr[-800:])
    time.sleep(a.decision_wait)            # Kafka grubuna katilsin
    print("karar servisi hazir")


def run_one(a, scn, mode, seed):
    rid = run_id(scn, mode, seed)
    env = {"SCENARIO": scn, "SEED": seed, "MODE": mode, "SPEED_FACTOR": a.speed, "KAFKA_BOOTSTRAP": a.bootstrap}
    cmd = ["run", "--rm", "--network", a.network, "-v", "%s:/work" % ROOT]
    for k, v in env.items():
        cmd += ["-e", "%s=%s" % (k, v)]
    r = docker(cmd + [a.image], capture_output=True, text=True)
    tail = [l for l in (r.stdout + r.stderr).splitlines() if "[runner]" in l or "HATA" in l or "Error" in l]
    if r.returncode != 0 or not done(rid):
        sys.exit("HATA: %s basarisiz:\n%s" % (rid, "\n".join(tail[-5:] or (r.stdout + r.stderr).splitlines()[-8:])))
    meta = json.load(open(RAW / rid / "run_meta.json"))
    expect = int(meta["sim_s"]) * INTERSECTIONS
    if meta["raw_messages"] < expect:
        print("  UYARI: %s: %d raw mesaj bekleniyordu %d" % (rid, meta["raw_messages"], expect))
    if mode == "adaptive":
        logs = docker(["logs", "decision"], capture_output=True, text=True)
        lines = [l for l in (logs.stdout + logs.stderr).splitlines() if "[karar]" in l and '"%s"' % rid in l]
        (RAW / rid / "decisions.log").write_text("\n".join(lines) + "\n", encoding="utf-8")


def stats(rid):
    rows = [(float(t.get("duration")), float(t.get("waitingTime")), float(t.get("timeLoss")))
            for t in ET.parse(RAW / rid / "tripinfo.xml").getroot().iter("tripinfo")]
    d, w, tl = zip(*rows)
    s = sorted(tl)
    dec = 0
    f = RAW / rid / "decisions.log"
    if f.exists():
        dec = sum(1 for l in open(f, encoding="utf-8") if "[karar]" in l)
    return {"vehicles": len(rows), "mean_duration_s": statistics.mean(d), "mean_waiting_s": statistics.mean(w),
            "mean_timeloss_s": statistics.mean(tl), "p95_timeloss_s": s[int(round(0.95 * (len(s) - 1)))],
            "decisions": dec}


def summarize(scns, modes, seeds):
    SUMMARY.mkdir(parents=True, exist_ok=True)
    rows = []
    for scn in scns:
        for seed in seeds:
            for mode in modes:
                rid = run_id(scn, mode, seed)
                if done(rid):
                    rows.append(dict(run_id=rid, scenario=scn, mode=mode, seed=seed, **stats(rid)))
    if not rows:
        print("ozetlenecek tamamlanmis kosu yok")
        return
    cols = ["run_id", "scenario", "mode", "seed", "vehicles", "mean_duration_s", "mean_waiting_s",
            "mean_timeloss_s", "p95_timeloss_s", "decisions"]
    with open(SUMMARY / "all_modes_runs.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, cols)
        w.writeheader()
        for r in rows:
            w.writerow({k: (round(v, 2) if isinstance(v, float) else v) for k, v in r.items()})
    metrics = ["mean_duration_s", "mean_waiting_s", "mean_timeloss_s", "p95_timeloss_s"]
    agg = []
    print("\n%-10s %-9s %5s %9s %11s %10s %8s" % ("senaryo", "mod", "seed#", "sure(sn)", "bekleme(sn)", "kayip(sn)", "p95"))
    for scn in scns:
        base = None
        by_mode = {}
        for mode in modes:
            g = [r for r in rows if r["scenario"] == scn and r["mode"] == mode]
            if not g:
                continue
            m = {k: statistics.mean(r[k] for r in g) for k in metrics}
            sd = statistics.pstdev([r["mean_timeloss_s"] for r in g]) if len(g) > 1 else 0.0
            agg.append(dict(scenario=scn, mode=mode, seeds=len(g), timeloss_sd_s=round(sd, 2),
                            **{k: round(v, 2) for k, v in m.items()}))
            print("%-10s %-9s %5d %9.1f %11.1f %10.1f %8.1f" % (scn, mode, len(g), m["mean_duration_s"],
                                                              m["mean_waiting_s"], m["mean_timeloss_s"], m["p95_timeloss_s"]))
            by_mode[mode] = m
            if mode == "fixed":
                base = m
            elif base:
                print("%-10s %-9s %5s %8.0f%% %10.0f%% %9.0f%% %7.0f%%" % (
                    "", "(fark)", "", *[100.0 * (m[k] - base[k]) / base[k] for k in metrics]))
        if "adaptive" in by_mode and "main_priority" in by_mode:
            ad, mp = by_mode["adaptive"], by_mode["main_priority"]
            print("%-10s %-9s %5s %8.0f%% %10.0f%% %9.0f%% %7.0f%%" % (
                "", "ad/mp", "", *[100.0 * (ad[k] - mp[k]) / mp[k] for k in metrics]))
    with open(SUMMARY / "all_modes_by_scenario.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, ["scenario", "mode", "seeds", "mean_duration_s", "mean_waiting_s", "mean_timeloss_s",
                               "p95_timeloss_s", "timeloss_sd_s"])
        w.writeheader()
        w.writerows(agg)
    print("\nYazildi: %s, %s" % (SUMMARY / "all_modes_runs.csv", SUMMARY / "all_modes_by_scenario.csv"))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scenarios", nargs="+")
    ap.add_argument("--seeds", nargs="+", type=int, default=[1, 2, 3])
    ap.add_argument("--modes", nargs="+", default=["fixed", "adaptive", "main_priority"],
                    help="fixed, adaptive, main_priority (sabit), side_priority, long_cycle")
    ap.add_argument("--speed", default="30", help="SPEED_FACTOR (0 = en hizli)")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--only-summary", action="store_true")
    ap.add_argument("--image", default="sumo-runner:dev")
    ap.add_argument("--decision-image", default="decision-service:dev")
    ap.add_argument("--network", default="traffic-net")
    ap.add_argument("--bootstrap", default="kafka:9092")
    ap.add_argument("--decision-wait", type=float, default=10.0)
    ap.add_argument("--input-mode", choices=["raw", "metrics"], default="raw", help="karar servisi girdisi: raw (traffic.raw) veya metrics (Spark traffic.metrics)")
    a = ap.parse_args()
    if a.scenarios is None:
        a.scenarios = [s for s in ("normal", "surge", "lane_drop") if (ROOT / "config" / "scenarios" / (s + ".yaml")).exists()]
    if not a.only_summary:
        todo = [(s, m, d) for s in a.scenarios for d in a.seeds for m in a.modes if a.force or not done(run_id(s, m, d))]
        print("Toplam %d kosu, %d yapilacak (speed=%s). Tahmini sure: ~%d dk" % (
            len(a.scenarios) * len(a.seeds) * len(a.modes), len(todo), a.speed,
            len(todo) * (3600 / max(float(a.speed), 1) / 60.0 + 0.5) if float(a.speed) > 0 else len(todo)))
        if any(m == "adaptive" for _, m, _ in todo):
            start_decision(a)
        t0 = time.time()
        for i, (scn, mode, seed) in enumerate(todo, 1):
            print("[%d/%d] %s ..." % (i, len(todo), run_id(scn, mode, seed)), flush=True)
            generate(a, scn, seed)
            t = time.time()
            run_one(a, scn, mode, seed)
            s = stats(run_id(scn, mode, seed))
            print("   bitti (%.0f sn): arac=%d kayip=%.1f bekleme=%.1f karar=%d" % (
                time.time() - t, s["vehicles"], s["mean_timeloss_s"], s["mean_waiting_s"], s["decisions"]), flush=True)
        if any(m == "adaptive" for _, m, _ in todo):
            docker(["rm", "-f", "decision"], capture_output=True)
        print("Toplam sure: %.1f dk" % ((time.time() - t0) / 60.0))
    summarize(a.scenarios, a.modes, a.seeds)


if __name__ == "__main__":
    main()
