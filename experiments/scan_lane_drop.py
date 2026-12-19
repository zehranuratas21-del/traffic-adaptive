"""lane_drop icin dogu yonu talebini tarar: her deger icin serit kapali/acik, sabit programla 1 saatlik kosu.
Kullanim: python3 experiments/scan_lane_drop.py 800 900 1000
Gecici dosyalari kendi siler."""
import subprocess, sys, shutil, re
from pathlib import Path
import yaml

vals = [int(x) for x in sys.argv[1:]] or [800, 900, 1000]
base = yaml.safe_load(open("config/scenarios/lane_drop.yaml", encoding="utf-8"))
tmp = Path("/tmp/zz_scan"); tmp.mkdir(exist_ok=True)
print("%-8s %-7s %9s %9s %9s %9s %9s" % ("dogu_vph", "serit", "kayip(sn)", "teleport", "ici@1800", "ici@2400", "ici@3000"))
for v in vals:
    for closed in (False, True):
        cfg = yaml.safe_load(yaml.safe_dump(base))
        cfg["name"] = "zz_%d_%s" % (v, "kapali" if closed else "acik")
        if not closed:
            cfg.pop("lane_closures", None)
        for f in cfg["flows"]:
            if f["name"] == "main_eastbound":
                f["vph"] = v
        y = tmp / (cfg["name"] + ".yaml")
        y.write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")
        out = subprocess.run([sys.executable, "sumo/make_scenario.py", str(y), "--seed", "1", "--run"],
                             capture_output=True, text=True).stdout
        tl = re.search(r"TimeLoss: ([\d.]+)", out)
        tp = re.search(r"Teleports: (\d+)", out)
        run = dict(re.findall(r"^\s+(\d+)\s+(\d+)\s+\d+\s+\d+\s*$", out, re.M))
        print("%-8d %-7s %9s %9s %9s %9s %9s" % (v, "kapali" if closed else "acik", tl.group(1) if tl else "?",
                                                 tp.group(1) if tp else "?", run.get("1800", "?"), run.get("2400", "?"), run.get("3000", "?")))
for p in Path("sumo/additional").glob("zz_*.closures.add.xml"):
    p.unlink()
for p in Path("sumo").glob("zz_*"):
    p.unlink()
for p in Path("sumo/routes").glob("zz_*"):
    p.unlink()
for p in Path("results/raw").glob("zz_*"):
    shutil.rmtree(p)
