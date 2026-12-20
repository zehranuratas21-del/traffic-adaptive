"""direction_shift icin talep taramasi: ikinci yarida ana yon talebi ve yan yol carpani degisirken
sabit 'fixed' ve sabit 'main_priority' programlarinin 1 saatlik sonucunu karsilastirir (Docker/Kafka gerekmez).
Kullanim: python3 experiments/scan_shift.py "350,2.2" "300,3.0" "250,3.5"     (ana_vph, yan_carpan)
Hedef: main_priority'nin fixed'e gore artik avantajli olmadigi (>= 0%) ama teleport olmayan bir nokta."""
import re, shutil, subprocess, sys
import xml.etree.ElementTree as ET
from pathlib import Path
import yaml

pairs = [tuple(float(x) for x in a.split(",")) for a in sys.argv[1:]] or [(350, 2.2), (300, 3.0), (250, 3.5)]
base = yaml.safe_load(open("config/scenarios/direction_shift.yaml", encoding="utf-8"))
tmp = Path("/tmp/zz_scan2"); tmp.mkdir(exist_ok=True)
TLS = Path("sumo/additional/tls_programs.add.xml")


def tls_variant(program, out):
    tree = ET.parse(TLS)
    root = tree.getroot()
    items = list(root)
    rest = [e for e in items if not (e.tag == "tlLogic" and e.get("programID") == program)]
    last = [e for e in items if e.tag == "tlLogic" and e.get("programID") == program]
    for e in items:
        root.remove(e)
    for e in rest + last:
        root.append(e)
    tree.write(out, encoding="utf-8", xml_declaration=True)


print("%-9s %-7s %-13s %9s %9s %9s" % ("ana2_vph", "yan_x", "program", "kayip(sn)", "teleport", "ici@3000"))
res = {}
for main2, k in pairs:
    cfg = yaml.safe_load(yaml.safe_dump(base))
    name = "zz_%d_%g" % (main2, k)
    cfg["name"] = name
    for f in cfg["flows"]:
        (t0, t1, v1), (t2, t3, v2) = f["profile"]
        f["profile"] = [[t0, t1, v1], [t2, t3, main2 if f["name"].startswith("main_") else round(v1 * k)]]
    y = tmp / (name + ".yaml")
    y.write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")
    subprocess.run([sys.executable, "sumo/make_scenario.py", str(y), "--seed", "1"], capture_output=True, text=True)
    for prog in ("fixed", "main_priority"):
        add = Path("sumo/additional/%s_%s.tls.add.xml" % (name, prog))
        tls_variant(prog, add)
        cfgtxt = Path("sumo/%s_s1.sumocfg" % name).read_text(encoding="utf-8").replace(
            "additional/tls_programs.add.xml", "additional/" + add.name)
        sc = Path("sumo/%s_%s_s1.sumocfg" % (name, prog))
        sc.write_text(cfgtxt, encoding="utf-8")
        out = tmp / (name + "_" + prog)
        out.mkdir(exist_ok=True)
        r = subprocess.run(["sumo", "-c", str(sc), "--seed", "1", "--no-step-log", "--no-warnings",
                            "--duration-log.statistics", "true", "--summary-output", str(out / "summary.xml"),
                            "--tripinfo-output", str(out / "tripinfo.xml")], capture_output=True, text=True).stdout
        tl = re.search(r"TimeLoss: ([\d.]+)", r)
        tp = re.search(r"Teleports: (\d+)", r)
        run = [s.get("running") for s in ET.parse(out / "summary.xml").getroot().iter("step") if int(float(s.get("time"))) == 3000]
        res[(main2, k, prog)] = float(tl.group(1)) if tl else None
        print("%-9d %-7g %-13s %9s %9s %9s" % (main2, k, prog, tl.group(1) if tl else "?", tp.group(1) if tp else "0", run[0] if run else "?"))
    a, b = res[(main2, k, "fixed")], res[(main2, k, "main_priority")]
    if a and b:
        print("          main_priority / fixed = %+.0f%%" % (100.0 * (b - a) / a))
for p in list(Path("sumo/additional").glob("zz_*")) + list(Path("sumo").glob("zz_*")) + list(Path("sumo/routes").glob("zz_*")):
    p.unlink()
for p in Path("results/raw").glob("zz_*"):
    shutil.rmtree(p)
