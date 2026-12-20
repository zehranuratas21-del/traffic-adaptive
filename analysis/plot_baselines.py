#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Sabit / adaptif / sabit ana-yon-oncelikli (main_priority) karsilastirma grafigi.

Girdi: results/summary/all_modes_by_scenario.csv (experiments/run_all.py uretir)
Cikti: results/summary/figures/baselines.png
Kullanim: python analysis/plot_baselines.py [--summary-dir results/summary]
"""
import argparse
import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

MODES = [("fixed", "Sabit zamanlı", "#9aa0a6"),
         ("adaptive", "Adaptif", "#1a73e8"),
         ("main_priority", "Sabit, ana yön öncelikli", "#f29900")]
SCENARIOS = ["normal", "surge", "lane_drop", "direction_shift"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--summary-dir", default="results/summary")
    a = ap.parse_args()
    sdir = Path(a.summary_dir)
    rows = list(csv.DictReader(open(sdir / "all_modes_by_scenario.csv", encoding="utf-8")))
    data = {(r["scenario"], r["mode"]): r for r in rows}
    scns = [s for s in SCENARIOS if any((s, m) in data for m, _, _ in MODES)]
    panels = [("mean_timeloss_s", "Ortalama zaman kaybı (sn)", "timeloss_sd_s"),
              ("p95_timeloss_s", "Zaman kaybı, 95. yüzdelik (sn)", None)]
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.6))
    w = 0.26
    for ax, (key, title, sdkey) in zip(axes, panels):
        top = 0.0
        for i, (mode, label, color) in enumerate(MODES):
            xs, ys, es = [], [], []
            for j, s in enumerate(scns):
                r = data.get((s, mode))
                if r is None:
                    continue
                xs.append(j + (i - 1) * w)
                ys.append(float(r[key]))
                es.append(float(r[sdkey]) if sdkey else 0.0)
            ax.bar(xs, ys, w, label=label, color=color, yerr=es if sdkey else None,
                   capsize=3, error_kw={"elinewidth": 1})
            for x, y, e in zip(xs, ys, es):
                ax.text(x, y + e + 1.5, "%.0f" % y, ha="center", va="bottom", fontsize=8)
                top = max(top, y + e)
        ax.set_xticks(range(len(scns)))
        ax.set_xticklabels(scns)
        ax.set_ylim(0, top * 1.28)
        ax.set_title(title)
        ax.grid(axis="y", color="#e8e8e8")
        ax.set_axisbelow(True)
    axes[0].legend(loc="upper left", fontsize=9)
    fig.suptitle("Sabit, adaptif ve sabit ana yön öncelikli kontrol: senaryo bazında", fontsize=12)
    fig.text(0.99, 0.01, "Çubuk: 3 tekrarın ortalaması; hata çizgisi: standart sapma (yalnızca zaman kaybı)",
             ha="right", fontsize=8, color="#666666")
    fig.tight_layout(rect=(0, 0.03, 1, 0.95))
    out = sdir / "figures"
    out.mkdir(parents=True, exist_ok=True)
    fig.savefig(out / "baselines.png", dpi=150)
    print("Yazildi:", out / "baselines.png")


if __name__ == "__main__":
    main()
