#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Senaryo YAML'indan seed'li rota dosyasi + sumocfg uretir; istenirse kosuyu yapip ozetler.

Kullanim (repo kokunden):
    python3 sumo/make_scenario.py config/scenarios/normal.yaml --seed 1          # sadece uret
    python3 sumo/make_scenario.py config/scenarios/normal.yaml --seed 1 --run    # uret + sabit zamanli kosu

Her akis bir 'edge' (giris kolu) ile tanimlanir. Rota, bu kenardan geriye (backward_m) ve ileriye
(forward_m) dogru duz giden kenar zinciri yurunerek kurulur. Ayni seed = birebir ayni rota dosyasi.
Cikti: sumo/routes/<ad>_s<seed>.rou.xml, sumo/<ad>_s<seed>.sumocfg, results/raw/<ad>_fixed_s<seed>/
"""
import argparse
import math
import random
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

try:
    import yaml
except ImportError:
    sys.exit("HATA: PyYAML yok. Kurun: sudo apt-get install -y python3-yaml")

STRAIGHT = ("s",)
SOFT = ("R", "r", "L", "l")


def ang(a, b):
    return abs(((a - b + 180.0) % 360.0) - 180.0)


class Net:
    def __init__(self, path):
        root = ET.parse(path).getroot()
        self.length, self.shape, self.nlanes = {}, {}, {}
        for e in root.iter("edge"):
            if e.get("function") == "internal":
                continue
            ln = e.find("lane")
            self.length[e.get("id")] = float(ln.get("length"))
            self.nlanes[e.get("id")] = len(e.findall("lane"))
            self.shape[e.get("id")] = [tuple(map(float, p.split(",")[:2])) for p in ln.get("shape").split()]
        self.succ, self.pred = {}, {}
        for c in root.iter("connection"):
            fr, to, d = c.get("from"), c.get("to"), c.get("dir")
            if fr.startswith(":") or to.startswith(":"):
                continue
            self.succ.setdefault(fr, {}).setdefault(d, set()).add(to)
            self.pred.setdefault(to, set()).add((fr, d))

    def b_start(self, e):
        (x1, y1), (x2, y2) = self.shape[e][0], self.shape[e][1]
        return (math.degrees(math.atan2(x2 - x1, y2 - y1)) + 360.0) % 360.0

    def b_end(self, e):
        (x1, y1), (x2, y2) = self.shape[e][-2], self.shape[e][-1]
        return (math.degrees(math.atan2(x2 - x1, y2 - y1)) + 360.0) % 360.0

    def forward(self, e, limit):
        chain, total, seen, cur = [], 0.0, {e}, e
        while total < limit:
            nxt = None
            for dirs in (STRAIGHT, ("R", "r"), ("L", "l")):
                for d in dirs:
                    c = sorted(self.succ.get(cur, {}).get(d, ()))
                    if c:
                        nxt = c[0]
                        break
                if nxt:
                    break
            if nxt is None or nxt in seen:
                break
            chain.append(nxt)
            seen.add(nxt)
            total += self.length[nxt]
            cur = nxt
        return chain

    def backward(self, e, limit):
        chain, total, seen, cur = [], 0.0, {e}, e
        while total < limit:
            cands = []
            for dirs in (STRAIGHT, SOFT):
                cands = sorted(p for p, d in self.pred.get(cur, ()) if d in dirs and p not in seen)
                if cands:
                    break
            if not cands:
                break
            p = min(cands, key=lambda x: (round(ang(self.b_end(x), self.b_start(cur)), 6), x))
            chain.append(p)
            seen.add(p)
            total += self.length[p]
            cur = p
        chain.reverse()
        return chain


def poisson_times(rng, segs):
    out = []
    for t0, t1, vph in segs:
        if vph <= 0:
            continue
        lam = vph / 3600.0
        t = t0 + rng.expovariate(lam)
        while t < t1:
            out.append(round(t, 2))
            t += rng.expovariate(lam)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("scenario")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--root", default=".")
    ap.add_argument("--net", default="sumo/network/net.net.xml")
    ap.add_argument("--run", action="store_true", help="sabit zamanli kosuyu yap ve ozetle")
    a = ap.parse_args()

    root = Path(a.root)
    cfg = yaml.safe_load(open(root / a.scenario, encoding="utf-8"))
    name, dur = cfg["name"], float(cfg.get("duration_s", 3600))
    dflt = cfg.get("defaults", {})
    net = Net(str(root / a.net))

    routes, vehicles = {}, []
    print("Senaryo: %s  seed=%d  sure=%d sn\n" % (name, a.seed, dur))
    print("%-18s %7s %6s  %s" % ("akis", "arac/sa", "uzunluk", "rota (ilk -> giris kolu -> son)"))
    for i, f in enumerate(cfg["flows"]):
        e = f["edge"]
        if e not in net.length:
            sys.exit("HATA: '%s' agda yok (akis %s)" % (e, f["name"]))
        back = net.backward(e, float(f.get("backward_m", dflt.get("backward_m", 400))))
        fwd = net.forward(e, float(f.get("forward_m", dflt.get("forward_m", 400))))
        chain = back + [e] + fwd
        routes[f["name"]] = chain
        segs = [tuple(s) for s in f["profile"]] if "profile" in f else [(0.0, dur, float(f["vph"]))]
        rng = random.Random(a.seed * 1000 + i)
        for k, t in enumerate(poisson_times(rng, segs)):
            vehicles.append((t, f["name"], k))
        total = sum(net.length[x] for x in chain)
        print("%-18s %7s %5.0f m  %s -> %s -> %s  (%d kenar)" % (
            f["name"], "/".join("%g" % s[2] for s in segs)[:7], total, chain[0], e, chain[-1], len(chain)))
        if total < 150:
            print("   UYARI: rota cok kisa; backward_m / forward_m artirin")
    vehicles.sort()
    addl = "additional/detectors.add.xml,additional/tls_programs.add.xml"
    closures = cfg.get("lane_closures") or []
    if closures:
        out_l = ['<?xml version="1.0" encoding="UTF-8"?>',
                 "<!-- Otomatik uretildi: sumo/make_scenario.py %s (lane_closures) -->" % a.scenario, "<additional>"]
        for ci, c in enumerate(closures):
            for e in c["edges"]:
                if e not in net.length:
                    sys.exit("HATA: lane_closures kenari agda yok: %s" % e)
                if not 0 <= int(c["lane"]) < net.nlanes[e]:
                    sys.exit("HATA: %s kenarinda %s numarali serit yok" % (e, c["lane"]))
                out_l.append('    <rerouter id="close%d_%s" edges="%s">' % (ci, e, e))
                out_l.append('        <interval begin="%g" end="%g">' % (c["begin"], c["end"]))
                out_l.append('            <closingLaneReroute id="%s_%d" disallow="all"/>' % (e, int(c["lane"])))
                out_l.append("        </interval>")
                out_l.append("    </rerouter>")
        out_l.append("</additional>")
        cl_file = root / "sumo" / "additional" / ("%s.closures.add.xml" % name)
        cl_file.write_text("\n".join(out_l) + "\n", encoding="utf-8")
        addl += ",additional/%s.closures.add.xml" % name
        print("\nSerit kapatma: %s (%d kural)" % (cl_file, len(closures)))

    rdir = root / "sumo" / "routes"
    rdir.mkdir(parents=True, exist_ok=True)
    rou = rdir / ("%s_s%d.rou.xml" % (name, a.seed))
    lines = ['<?xml version="1.0" encoding="UTF-8"?>',
             "<!-- Otomatik uretildi: sumo/make_scenario.py %s, seed=%d -->" % (a.scenario, a.seed),
             "<routes>", '    <vType id="car" vClass="passenger"/>']
    for rn, ch in routes.items():
        lines.append('    <route id="%s" edges="%s"/>' % (rn, " ".join(ch)))
    for t, rn, k in vehicles:
        lines.append('    <vehicle id="%s.%d" type="car" route="%s" depart="%.2f" departLane="best" departSpeed="max"/>'
                     % (rn, k, rn, t))
    lines.append("</routes>")
    rou.write_text("\n".join(lines) + "\n", encoding="utf-8")

    scfg = root / "sumo" / ("%s_s%d.sumocfg" % (name, a.seed))
    scfg.write_text("""<?xml version="1.0" encoding="UTF-8"?>
<configuration>
    <input>
        <net-file value="network/net.net.xml"/>
        <route-files value="routes/%s_s%d.rou.xml"/>
        <additional-files value="%s"/>
    </input>
    <time>
        <begin value="0"/>
        <end value="%d"/>
    </time>
    <processing>
        <time-to-teleport value="300"/>
    </processing>
    <report>
        <no-step-log value="true"/>
        <no-warnings value="true"/>
    </report>
</configuration>
""" % (name, a.seed, addl, dur), encoding="utf-8")
    print("\nYazildi:\n  %s  (%d arac)\n  %s" % (rou, len(vehicles), scfg))

    if a.run:
        sumo = shutil.which("sumo")
        if not sumo:
            sys.exit("HATA: sumo komutu bulunamadi")
        out = root / "results" / "raw" / ("%s_fixed_s%d" % (name, a.seed))
        out.mkdir(parents=True, exist_ok=True)
        cmd = [sumo, "-c", str(scfg), "--seed", str(a.seed), "--tripinfo-output", str(out / "tripinfo.xml"),
               "--summary-output", str(out / "summary.xml"), "--duration-log.statistics", "true"]
        print("\nKosu basliyor (sabit zamanli, %d sn) ..." % dur)
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            print(res.stdout[-1500:], res.stderr[-1500:])
            sys.exit("HATA: sumo basarisiz")
        txt = res.stdout.splitlines()
        start = next((i for i, l in enumerate(txt) if l.startswith("Simulation ended")), 0)
        print("\n".join(txt[start:]))
        if not any(l.startswith("Teleports") for l in txt):
            print("Teleports: 0   (yani isiklarda kilitlenme yok)")
        print("\nZaman cizelgesi (10 dk adimla):  zaman  icerde  bekleyen(sokulamayan)  duran")
        last = -1
        for st in ET.parse(out / "summary.xml").getroot().iter("step"):
            t = int(float(st.get("time")))
            if t // 600 != last // 600 and t % 600 == 0 or t == int(dur) - 1:
                print("   %5d  %6s  %6s  %6s" % (t, st.get("running"), st.get("waiting"), st.get("halting")))
            last = t
        print("\nCiktilar: %s" % out)


if __name__ == "__main__":
    main()
