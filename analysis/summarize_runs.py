"""Deney koşularını özetler.

Her koşu için trafik metriklerini hesaplar, senaryo x mod için 3 seed'in
ortalamasını ve standart sapmasını alır, sabit zamanlıya göre yüzde iyileşmeyi bulur.

Beklenen klasör yapısı:  <results-dir>/<senaryo>_<mod>_s<seed>/tripinfo.xml
                         örn. results/raw/surge_adaptive_s2/tripinfo.xml
Modlar: fixed (sabit zamanlı), adaptive (adaptif), main_priority (sabit, ana yön öncelikli)

Çalıştırma:
    python analysis/summarize_runs.py --results-dir results/raw --out-dir results/summary
Deneme (SAHTE veriyle, sadece test):
    python analysis/summarize_runs.py --demo
"""
import argparse
import random
import re
from pathlib import Path

import pandas as pd

from tripinfo import read_tripinfo, traffic_metrics

RUN_PATTERN = re.compile(r"^(?P<scenario>.+)_(?P<mode>fixed|adaptive|main_priority)_s(?P<seed>\d+)$")
LOWER_IS_BETTER = ["avg_waiting_s", "avg_travel_time_s", "avg_time_loss_s", "avg_stops"]
HIGHER_IS_BETTER = ["avg_speed_ms", "throughput_veh_h"]
METRICS = LOWER_IS_BETTER + HIGHER_IS_BETTER


def collect_runs(results_dir):
    """Klasördeki her koşunun metriklerini tek tabloda toplar."""
    rows = []
    for run_dir in sorted(Path(results_dir).iterdir()):
        match = RUN_PATTERN.match(run_dir.name)
        tripinfo = run_dir / "tripinfo.xml"
        if not run_dir.is_dir() or not match or not tripinfo.exists():
            continue
        metrics = traffic_metrics(read_tripinfo(tripinfo))
        rows.append({"run_id": run_dir.name, **match.groupdict(), **metrics})
    return pd.DataFrame(rows)


def compare(runs, baseline="fixed", candidate="adaptive"):
    """Senaryo x mod istatistikleri ve baseline -> candidate yüzde iyileşme tablosu."""
    stats = runs.groupby(["scenario", "mode"])[METRICS].agg(["mean", "std"])
    rows = []
    for scenario in sorted(runs["scenario"].unique()):
        for metric in METRICS:
            try:
                base = stats.loc[(scenario, baseline), (metric, "mean")]
                cand = stats.loc[(scenario, candidate), (metric, "mean")]
            except KeyError:
                continue
            change = (cand - base) / base * 100 if base else float("nan")
            improvement = -change if metric in LOWER_IS_BETTER else change
            rows.append({
                "scenario": scenario,
                "metric": metric,
                f"{baseline}_mean": round(base, 2),
                f"{candidate}_mean": round(cand, 2),
                "improvement_pct": round(improvement, 1),
            })
    return stats, pd.DataFrame(rows)


def make_demo(root):
    """3 senaryo x 2 mod x 3 seed için SAHTE tripinfo dosyaları üretir (sadece test)."""
    base_wait = {"normal": 20, "surge": 45, "lane_drop": 60}
    for scenario, wait in base_wait.items():
        for mode in ("fixed", "adaptive"):
            for seed in (1, 2, 3):
                rnd = random.Random(f"{scenario}-{mode}-{seed}")
                factor = 0.8 if mode == "adaptive" else 1.0
                run_dir = Path(root) / f"{scenario}_{mode}_s{seed}"
                run_dir.mkdir(parents=True, exist_ok=True)
                lines = ["<tripinfos>"]
                for i in range(300):
                    w = max(0.0, rnd.gauss(wait * factor, wait * 0.3))
                    length = rnd.uniform(300, 800)
                    duration = length / rnd.uniform(8, 13) + w
                    arrival = i * 12 + duration
                    lines.append(
                        f'  <tripinfo id="veh{i}" arrival="{arrival:.2f}" duration="{duration:.2f}" '
                        f'routeLength="{length:.2f}" waitingTime="{w:.2f}" '
                        f'waitingCount="{int(w // 15)}" timeLoss="{w * 1.2:.2f}"/>'
                    )
                lines.append("</tripinfos>")
                (run_dir / "tripinfo.xml").write_text("\n".join(lines), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description="Deney koşularını özetler.")
    parser.add_argument("--results-dir", default="results/raw")
    parser.add_argument("--out-dir", default="results/summary")
    parser.add_argument("--demo", action="store_true", help="sahte veriyle dene")
    args = parser.parse_args()

    results_dir, out_dir = Path(args.results_dir), Path(args.out_dir)
    if args.demo:
        results_dir = Path("results/raw/_demo")
        out_dir = results_dir / "summary"
        make_demo(results_dir)
        print("UYARI: Sahte (demo) veri kullanılıyor, sonuçlar gerçek değildir.\n")

    runs = collect_runs(results_dir)
    if runs.empty:
        print(f"Koşu bulunamadı: {results_dir}")
        return

    out_dir.mkdir(parents=True, exist_ok=True)
    stats, comparison = compare(runs, "fixed", "adaptive")
    runs.round(3).to_csv(out_dir / "runs.csv", index=False)
    stats.round(3).to_csv(out_dir / "scenario_mode_stats.csv")
    comparison.to_csv(out_dir / "comparison.csv", index=False)
    if "main_priority" in set(runs["mode"]):
        _, vs_static = compare(runs, "main_priority", "adaptive")
        vs_static.to_csv(out_dir / "comparison_vs_main_priority.csv", index=False)

    print(f"{len(runs)} koşu okundu, sonuçlar: {out_dir}\n")
    print("Sabit zamanlı -> adaptif:")
    print(comparison.to_string(index=False))


if __name__ == "__main__":
    main()