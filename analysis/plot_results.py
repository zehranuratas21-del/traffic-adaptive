"""Deney özet tablolarından rapor grafiklerini çizer.

Girdi : summarize_runs.py çıktıları (runs.csv, comparison.csv)
Çıktı : <summary-dir>/figures/*.png

Çalıştırma:
    python analysis/plot_results.py --summary-dir results/summary --runs-dir results/raw
    python analysis/plot_results.py --summary-dir results/raw/_demo/summary      (demo veri)
    python analysis/plot_results.py --summary-dir results/summary --latency      (+ ClickHouse'tan gecikme)

--runs-dir verilirse koşu klasörlerindeki decisions.log dosyalarından
karar gecikmesi (ölçüm -> karar) grafiği de çizilir.
"""
import argparse
import base64
import io
import json
import os
import urllib.parse
import urllib.request
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # ekran açmadan dosyaya çiz
import matplotlib.pyplot as plt
import pandas as pd

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

METRIC_LABELS = {
    "avg_waiting_s": "Ortalama bekleme süresi (sn)",
    "avg_travel_time_s": "Ortalama seyahat süresi (sn)",
    "avg_time_loss_s": "Ortalama zaman kaybı (sn)",
    "avg_stops": "Araç başına duruş sayısı",
    "avg_speed_ms": "Ortalama hız (m/s)",
    "throughput_veh_h": "Throughput (araç/saat)",
}
MODE_ORDER = ["fixed", "main_priority", "adaptive"]
MODE_LABELS = {"fixed": "Sabit zamanlı", "main_priority": "Sabit (ana yön öncelikli)", "adaptive": "Adaptif"}
MODE_COLORS = {"fixed": "#9aa0a6", "main_priority": "#f9ab00", "adaptive": "#1a73e8"}
SCENARIO_ORDER = ["normal", "surge", "lane_drop", "direction_shift"]


def ordered(scenarios):
    """Senaryoları sabit bir sıraya koyar, bilinmeyenleri sona ekler."""
    known = [s for s in SCENARIO_ORDER if s in scenarios]
    return known + sorted(set(scenarios) - set(known))


def plot_metric(runs, metric, out_path):
    """Bir metrik için senaryo x mod çubuk grafiği (ortalama + standart sapma)."""
    stats = runs.groupby(["scenario", "mode"])[metric].agg(["mean", "std"]).reset_index()
    scenarios = ordered(stats["scenario"].unique())
    modes = [m for m in MODE_ORDER if m in set(stats["mode"])]
    width = 0.8 / len(modes)

    fig, ax = plt.subplots(figsize=(8, 4.4))
    for i, mode in enumerate(modes):
        sub = stats[stats["mode"] == mode].set_index("scenario").reindex(scenarios)
        xs = [x + (i - (len(modes) - 1) / 2) * width for x in range(len(scenarios))]
        ax.bar(xs, sub["mean"], width, yerr=sub["std"], capsize=3,
               label=MODE_LABELS.get(mode, mode), color=MODE_COLORS.get(mode))

    ax.set_xticks(range(len(scenarios)))
    ax.set_xticklabels(scenarios)
    ax.set_ylabel(METRIC_LABELS[metric])
    ax.set_title(f"{METRIC_LABELS[metric]}: senaryo × kontrol modu")
    ax.legend(fontsize=8)
    ax.grid(axis="y", alpha=0.3)
    ax.set_axisbelow(True)
    fig.text(0.99, 0.01, "Çubuk: 3 tekrarın ortalaması, hata çizgisi: standart sapma",
             ha="right", fontsize=8, color="#666")
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def plot_improvement(comparison, out_path):
    """Adaptif kontrolün sabit zamanlıya göre yüzde iyileşmesi (metrik x senaryo)."""
    pivot = comparison.pivot(index="metric", columns="scenario", values="improvement_pct")
    pivot = pivot.reindex([m for m in METRIC_LABELS if m in pivot.index])
    pivot = pivot[ordered(pivot.columns)]
    pivot.index = [METRIC_LABELS[m] for m in pivot.index]

    ax = pivot.plot(kind="barh", figsize=(8, 4.8))
    ax.axvline(0, color="black", linewidth=0.8)
    ax.set_xlabel("Adaptif kontrolün sabit zamanlıya göre iyileşmesi (%)")
    ax.set_title("Adaptif kontrol ile yüzde iyileşme (pozitif = daha iyi)")
    ax.grid(axis="x", alpha=0.3)
    ax.set_axisbelow(True)
    ax.legend(title="Senaryo")
    ax.invert_yaxis()
    fig = ax.get_figure()
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def query_clickhouse(sql):
    """ClickHouse'a bilgisayardan (localhost) sorgu atar, sonucu tablo olarak döndürür."""
    port = os.getenv("CLICKHOUSE_HTTP_PORT", "8123")
    user = os.getenv("CLICKHOUSE_USER", "traffic")
    password = os.getenv("CLICKHOUSE_PASSWORD", "change_me")
    url = f"http://localhost:{port}/?" + urllib.parse.urlencode({"query": sql + " FORMAT CSVWithNames"})
    token = base64.b64encode(f"{user}:{password}".encode()).decode()
    request = urllib.request.Request(url, headers={"Authorization": f"Basic {token}"})
    with urllib.request.urlopen(request, timeout=10) as response:
        return pd.read_csv(io.StringIO(response.read().decode("utf-8")))


def plot_latency(out_path):
    """Uçtan uca gecikme dağılımı (ölçüm -> plan uygulandı), koşu bazında kutu grafiği."""
    df = query_clickhouse(
        "SELECT run_id, (t_applied_ms - t_produce_ref_ms) / 1000 AS latency_s "
        "FROM traffic.signal_applied ORDER BY run_id"
    )
    if df.empty:
        print("Gecikme verisi yok (signal_applied boş), grafik atlandı.")
        return
    runs = list(df["run_id"].unique())
    data = [df.loc[df["run_id"] == r, "latency_s"] for r in runs]

    fig, ax = plt.subplots(figsize=(max(6, len(runs) * 0.8), 4.2))
    ax.boxplot(data, tick_labels=runs)
    ax.set_ylabel("Uçtan uca gecikme (sn)")
    ax.set_title("Uçtan uca gecikme: ölçüm → plan uygulandı")
    ax.grid(axis="y", alpha=0.3)
    plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def read_decision_latency(runs_dir):
    """Koşu klasörlerindeki decisions.log'lardan ölçüm -> karar gecikmesini (sn) okur."""
    rows = []
    for log in sorted(Path(runs_dir).glob("*/decisions.log")):
        for line in log.read_text(encoding="utf-8").splitlines():
            if "{" not in line:
                continue
            d = json.loads(line[line.index("{"):])
            scenario = d["run_id"].rsplit("_", 2)[0]
            rows.append({"scenario": scenario,
                         "latency_s": (d["t_decision_ms"] - d["t_produce_ref_ms"]) / 1000})
    return pd.DataFrame(rows)


def plot_decision_latency(df, out_path):
    """Ölçüm -> karar gecikmesi, senaryo bazında kutu grafiği (log ölçek)."""
    scenarios = ordered(df["scenario"].unique())
    data = [df.loc[df["scenario"] == s, "latency_s"] for s in scenarios]
    fig, ax = plt.subplots(figsize=(7, 4.2))
    ax.boxplot(data, tick_labels=[f"{s}\n(n={len(d)})" for s, d in zip(scenarios, data)])
    ax.set_yscale("log")
    ax.set_ylabel("Gecikme (sn, log ölçek)")
    ax.set_title("Ölçüm → karar gecikmesi (adaptif koşular)")
    ax.grid(axis="y", alpha=0.3, which="both")
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description="Deney sonuç grafiklerini çizer.")
    parser.add_argument("--summary-dir", default="results/summary")
    parser.add_argument("--runs-dir", help="decisions.log'lardan karar gecikmesi grafiği için koşu klasörü")
    parser.add_argument("--latency", action="store_true", help="ClickHouse'tan gecikme grafiği de çiz")
    args = parser.parse_args()

    summary_dir = Path(args.summary_dir)
    figures = summary_dir / "figures"
    figures.mkdir(parents=True, exist_ok=True)

    runs = pd.read_csv(summary_dir / "runs.csv")
    comparison = pd.read_csv(summary_dir / "comparison.csv")

    for metric in METRIC_LABELS:
        if metric in runs.columns:
            plot_metric(runs, metric, figures / f"{metric}.png")
    plot_improvement(comparison, figures / "improvement.png")
    if args.runs_dir:
        latency = read_decision_latency(args.runs_dir)
        if latency.empty:
            print("decisions.log bulunamadı, karar gecikmesi grafiği atlandı.")
        else:
            plot_decision_latency(latency, figures / "decision_latency.png")
            q = latency["latency_s"].quantile([0.5, 0.95])
            print(f"Karar gecikmesi: n={len(latency)}, p50={q[0.5]:.2f} sn, "
                  f"p95={q[0.95]:.2f} sn, maks={latency['latency_s'].max():.2f} sn")
    if args.latency:
        plot_latency(figures / "latency.png")

    print(f"Grafikler kaydedildi: {figures}")
    for path in sorted(figures.glob("*.png")):
        print(f"  - {path.name}")


if __name__ == "__main__":
    main()