#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SUMO agindan E2 dedektorlerini, sinyal programlarini ve kavsak config'ini uretir.

Girdi : sumo/network/net.net.xml
Cikti : sumo/additional/detectors.add.xml      (her giris seridine bir E2 dedektoru)
        sumo/additional/tls_programs.add.xml   (fixed, main_priority, side_priority, long_cycle)
        config/intersections.yaml              (J1..Jn -> tls id, dedektorler, programlar)

Repo kokunden calistirin:
    python3 sumo/network/gen_sumo_config.py            # uret
    python3 sumo/network/gen_sumo_config.py --check    # uret + SUMO'da dene

Kavsaklar otomatik secilir: en az --min-links sinyal baglantisi olan isik gruplari
(yaya gecidi gibi 1-2 baglantili isiklar elenir). Ana yon (main), --axis dereceye
yakin (+-45) olan giris yollaridir; 90 = dogu-bati bulvar. Dosyalari elle duzenlemeyin,
ag degisirse bu scripti yeniden calistirin.
"""
import argparse
import math
import os
import shutil
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

PROGRAMS = ["fixed", "main_priority", "side_priority", "long_cycle"]
WRITE_ORDER = ["main_priority", "side_priority", "long_cycle", "fixed"]  # son yuklenen program baslangicta aktif olur


def fmt(x):
    return "%g" % x


def axis_diff(bearing, axis):
    """Iki dogrultu (yon ayirt etmeden) arasindaki aci farki, 0..90."""
    return abs(((bearing - axis + 90.0) % 180.0) - 90.0)


class Net:
    def __init__(self, path):
        root = ET.parse(path).getroot()
        self.lanes = {}        # lane id -> (edge id, index, length)
        self.edge_end = {}     # edge id -> ((x1, y1), (x2, y2)) son iki nokta
        for e in root.iter("edge"):
            if e.get("function") == "internal":
                continue
            for ln in e.findall("lane"):
                self.lanes[ln.get("id")] = (e.get("id"), int(ln.get("index")), float(ln.get("length")))
            pts = [tuple(map(float, p.split(",")[:2])) for p in e.find("lane").get("shape").split()]
            self.edge_end[e.get("id")] = (pts[-2], pts[-1])
        self.junctions = {j.get("id"): (float(j.get("x")), float(j.get("y"))) for j in root.iter("junction")}
        self.tls = {}          # id -> {"offset", "type", "phases": [(dur, state)]}
        for t in root.iter("tlLogic"):
            self.tls[t.get("id")] = {
                "offset": t.get("offset", "0"),
                "type": t.get("type", "static"),
                "phases": [(float(p.get("duration")), p.get("state")) for p in t.findall("phase")],
            }
        self.links = {}        # tls id -> [(linkIndex, edge id, lane id)]
        self.preds = {}        # lane id -> {onceki lane id}
        for c in root.iter("connection"):
            fr = c.get("from")
            if fr.startswith(":"):
                continue
            fl = "%s_%s" % (fr, c.get("fromLane"))
            tl = "%s_%s" % (c.get("to"), c.get("toLane"))
            self.preds.setdefault(tl, set()).add(fl)
            if c.get("tl") is not None:
                self.links.setdefault(c.get("tl"), []).append((int(c.get("linkIndex")), fr, fl))

    def bearing(self, edge):
        (x1, y1), (x2, y2) = self.edge_end[edge]
        return (math.degrees(math.atan2(x2 - x1, y2 - y1)) + 360.0) % 360.0

    def position(self, tls_id):
        if tls_id in self.junctions:
            return self.junctions[tls_id]
        pts = [self.edge_end[e][1] for _, e, _ in self.links.get(tls_id, [])]
        if not pts:
            return (0.0, 0.0)
        return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))


def build_detector(net, lane, det_len):
    """lane'in son det_len metresini kaplayan E2; gerekirse geriye dogru seritleri ekler."""
    segs, remaining, cur, seen = [], det_len, lane, set()
    while True:
        length = net.lanes[cur][2]
        take = min(remaining, length)
        segs.append([cur, length - take, length])
        remaining -= take
        seen.add(cur)
        if remaining <= 0.5:
            break
        preds = net.preds.get(cur, set())
        if len(preds) != 1:
            break
        cur = next(iter(preds))
        if cur in seen:
            break
    segs.reverse()
    segs[0][1] = math.ceil(segs[0][1] * 100) / 100.0
    segs[-1][2] = math.floor(segs[-1][2] * 100) / 100.0
    if len(segs) == 1:
        covered = segs[0][2] - segs[0][1]
    else:
        covered = (net.lanes[segs[0][0]][2] - segs[0][1]) \
            + sum(net.lanes[s[0]][2] for s in segs[1:-1]) + segs[-1][2]
    return segs, covered


def classify(state, main_links, side_links, permanent):
    gm = any(state[i] in "Gg" for i in main_links if i not in permanent)
    gs = any(state[i] in "Gg" for i in side_links if i not in permanent)
    if gm and gs:
        return "mixed"
    if gm:
        return "main"
    if gs:
        return "side"
    return "trans"


def scale(durs, target, min_green):
    total = sum(durs)
    new = [max(min_green, int(round(d * target / total))) for d in durs]
    new[new.index(max(new))] += int(round(target)) - sum(new)
    return new


def make_programs(phases, kinds, share, long_factor, min_green):
    base = [(d, s) for d, s in phases]
    progs = {"fixed": base}
    mi = [i for i, k in enumerate(kinds) if k == "main"]
    si = [i for i, k in enumerate(kinds) if k == "side"]
    warn = None
    if mi and si:
        budget = int(round(sum(phases[i][0] for i in mi + si)))
        for name, msh in (("main_priority", share), ("side_priority", 1.0 - share)):
            mt = int(round(budget * msh))
            mt = min(max(mt, min_green * len(mi)), budget - min_green * len(si))
            md = scale([phases[i][0] for i in mi], mt, min_green)
            sd = scale([phases[i][0] for i in si], budget - mt, min_green)
            p = list(base)
            for i, d in zip(mi, md):
                p[i] = (d, phases[i][1])
            for i, d in zip(si, sd):
                p[i] = (d, phases[i][1])
            progs[name] = p
    else:
        warn = "ana/yan fazlari ayrilamadi: priority programlari fixed ile ayni"
        progs["main_priority"] = list(base)
        progs["side_priority"] = list(base)
    progs["long_cycle"] = [
        (int(round(d * long_factor)) if kinds[i] in ("main", "side", "mixed") else d, s)
        for i, (d, s) in enumerate(base)
    ]
    return progs, warn


def q(s):
    return '"%s"' % str(s).replace('"', '\\"')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=".", help="repo koku (varsayilan: bulundugunuz klasor)")
    ap.add_argument("--net", default="sumo/network/net.net.xml")
    ap.add_argument("--out-additional", default="sumo/additional")
    ap.add_argument("--yaml", default="config/intersections.yaml")
    ap.add_argument("--tls", nargs="*", help="elle tls id listesi (verilmezse otomatik)")
    ap.add_argument("--min-links", type=int, default=8, help="otomatik secimde en az baglanti sayisi")
    ap.add_argument("--axis", type=float, default=90.0, help="ana cadde yonu (derece, 0=kuzey, 90=dogu)")
    ap.add_argument("--prefix", default="J")
    ap.add_argument("--det-length", type=float, default=100.0, help="E2 dedektor uzunlugu (m)")
    ap.add_argument("--priority-share", type=float, default=0.65, help="oncelikli yonun yesil payi")
    ap.add_argument("--long-factor", type=float, default=1.5)
    ap.add_argument("--min-green", type=int, default=10)
    ap.add_argument("--check", action="store_true", help="uretilenleri SUMO + TraCI ile dene")
    ap.add_argument("--check-routes", default=None, help="--check icin istege bagli rota dosyasi")
    a = ap.parse_args()

    root = Path(a.root)
    net_path = root / a.net
    if not net_path.exists():
        sys.exit("HATA: %s yok. Once sumo/network/build_network.sh calistirin." % net_path)
    net = Net(str(net_path))

    print("Agdaki sinyal gruplari:")
    cands = []
    for tid, t in sorted(net.tls.items(), key=lambda kv: net.position(kv[0])):
        n = len(t["phases"][0][1])
        x, y = net.position(tid)
        use = (tid in a.tls) if a.tls else (n >= a.min_links)
        print("  %s %-60s baglanti=%-3d faz=%d  x=%.0f y=%.0f" % ("*" if use else " ", tid[:60], n, len(t["phases"]), x, y))
        if use:
            cands.append(tid)
    if not cands:
        sys.exit("HATA: kavsak secilemedi (--min-links dusurun ya da --tls verin).")
    rad = math.radians(a.axis)
    cands.sort(key=lambda t: net.position(t)[0] * math.sin(rad) + net.position(t)[1] * math.cos(rad))
    jmap = {"%s%d" % (a.prefix, i + 1): t for i, t in enumerate(cands)}

    det_xml = ['<?xml version="1.0" encoding="UTF-8"?>',
               "<!-- Otomatik uretildi: sumo/network/gen_sumo_config.py. Elle duzenlemeyin. -->",
               '<additional xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"'
               ' xsi:noNamespaceSchemaLocation="http://sumo.dlr.de/xsd/additional_file.xsd">']
    tls_xml = list(det_xml)
    y = ["# Otomatik uretildi: python3 sumo/network/gen_sumo_config.py (elle duzenlemeyin)",
         "network:",
         "  net_file: %s" % q(a.net),
         "  additional_files:",
         "    - %s" % q(a.out_additional + "/detectors.add.xml"),
         "    - %s" % q(a.out_additional + "/tls_programs.add.xml"),
         "default_program: fixed",
         "programs: [%s]" % ", ".join(PROGRAMS),
         "generator:",
         "  main_axis_deg: %s" % fmt(a.axis),
         "  detector_length_m: %s" % fmt(a.det_length),
         "  priority_share: %s" % fmt(a.priority_share),
         "  long_cycle_factor: %s" % fmt(a.long_factor),
         "intersections:"]
    detectors = {}
    print()
    for jid, tid in jmap.items():
        t = net.tls[tid]
        n = len(t["phases"][0][1])
        group = {}
        approach = {"main": {}, "side": {}}
        for idx, edge, lane in net.links[tid]:
            b = net.bearing(edge)
            g = "main" if axis_diff(b, a.axis) <= 45 else "side"
            group[idx] = g
            approach[g].setdefault(edge, round(b))
        main_links = [i for i, g in group.items() if g == "main"]
        side_links = [i for i, g in group.items() if g == "side"]
        permanent = {i for i in range(n) if all(s[i] in "Gg" for _, s in t["phases"])}
        kinds = [classify(s, main_links, side_links, permanent) for _, s in t["phases"]]
        progs, warn = make_programs(t["phases"], kinds, a.priority_share, a.long_factor, a.min_green)

        for name in WRITE_ORDER:
            tls_xml.append('    <tlLogic id=%s type=%s programID=%s offset=%s>' % (q(tid), q(t["type"]), q(name), q(t["offset"])))
            for d, s in progs[name]:
                tls_xml.append('        <phase duration=%s state=%s/>' % (q(fmt(d)), q(s)))
            tls_xml.append("    </tlLogic>")

        lanes = {"main": [], "side": []}
        for idx, edge, lane in sorted(set(net.links[tid])):
            g = group[idx]
            if lane not in lanes[g]:
                lanes[g].append(lane)
        det_ids = {"main": [], "side": []}
        short = []
        det_xml.append("    <!-- %s : %s -->" % (jid, tid))
        for g in ("main", "side"):
            for lane in lanes[g]:
                segs, covered = build_detector(net, lane, a.det_length)
                did = "e2_%s_%s" % (jid, lane)
                det_ids[g].append(did)
                if covered < 30:
                    short.append("%s (%.0f m)" % (lane, covered))
                if len(segs) == 1:
                    det_xml.append('    <laneAreaDetector id=%s lane=%s pos=%s endPos=%s period="1" file="NUL"/>'
                                   % (q(did), q(segs[0][0]), q(fmt(segs[0][1])), q(fmt(segs[0][2]))))
                else:
                    det_xml.append('    <laneAreaDetector id=%s lanes=%s pos=%s endPos=%s period="1" file="NUL"/>'
                                   % (q(did), q(" ".join(s[0] for s in segs)), q(fmt(segs[0][1])), q(fmt(segs[-1][2]))))
        detectors[jid] = det_ids

        x, yy = net.position(tid)
        y += ["  %s:" % jid,
              "    tls_id: %s" % q(tid),
              "    x: %.1f" % x,
              "    y: %.1f" % yy,
              "    approaches:"]
        for g in ("main", "side"):
            y.append("      %s:" % g)
            for e, b in sorted(approach[g].items()):
                y.append("        - {edge: %s, bearing: %d}" % (q(e), b))
        y.append("    detectors:")
        for g in ("main", "side"):
            y.append("      %s:" % g)
            for did in det_ids[g]:
                y.append("        - %s" % q(did))
        y.append("    cycle_s: {%s}" % ", ".join("%s: %s" % (p, fmt(sum(d for d, _ in progs[p]))) for p in PROGRAMS))

        desc = " ".join("%s(%s)" % (k, fmt(d)) for k, (d, _) in zip(kinds, progs["fixed"]))
        print("%s  %s" % (jid, tid[:50]))
        print("    ana yon: %s | yan yol: %s" % (sorted(approach["main"].values()), sorted(approach["side"].values())))
        print("    fixed fazlari : %s" % desc)
        for p in PROGRAMS[1:]:
            print("    %-14s: %s  (dongu %s sn)" % (p, " ".join(fmt(d) for d, _ in progs[p]), fmt(sum(d for d, _ in progs[p]))))
        print("    dedektor: ana %d, yan %d%s" % (len(det_ids["main"]), len(det_ids["side"]),
                                              ("  | KISA SERIT: " + ", ".join(short)) if short else ""))
        if permanent:
            print("    surekli yesil baglanti sayisi: %d (siniflandirmada yok sayildi)" % len(permanent))
        if "mixed" in kinds:
            print("    UYARI: karisik faz var (ana+yan ayni anda yesil); bu fazlar priority programlarinda degismez")
        if warn:
            print("    UYARI: " + warn)

    det_xml.append("</additional>")
    tls_xml.append("</additional>")
    out_add = root / a.out_additional
    out_add.mkdir(parents=True, exist_ok=True)
    (out_add / "detectors.add.xml").write_text("\n".join(det_xml) + "\n", encoding="utf-8")
    (out_add / "tls_programs.add.xml").write_text("\n".join(tls_xml) + "\n", encoding="utf-8")
    yml = root / a.yaml
    yml.parent.mkdir(parents=True, exist_ok=True)
    yml.write_text("\n".join(y) + "\n", encoding="utf-8")
    print("\nYazildi:\n  %s\n  %s\n  %s" % (out_add / "detectors.add.xml", out_add / "tls_programs.add.xml", yml))

    if a.check:
        sys.exit(0 if run_check(root, a, jmap, detectors) else 1)


def run_check(root, a, jmap, detectors):
    try:
        import traci
    except ImportError:
        home = os.environ.get("SUMO_HOME")
        if not home:
            print("HATA: traci bulunamadi ve SUMO_HOME tanimli degil")
            return False
        sys.path.append(os.path.join(home, "tools"))
        import traci
    sumo = shutil.which("sumo")
    if not sumo:
        print("HATA: sumo komutu bulunamadi")
        return False
    adds = ",".join(str(root / a.out_additional / f) for f in ("detectors.add.xml", "tls_programs.add.xml"))
    cmd = [sumo, "-n", str(root / a.net), "-a", adds, "--no-step-log", "--no-warnings", "--end", "3000"]
    if a.check_routes:
        cmd += ["-r", a.check_routes]
    print("\n--check: SUMO basliyor ...")
    traci.start(cmd)
    ok = True
    try:
        for jid, tid in jmap.items():
            have = {l.programID for l in traci.trafficlight.getAllProgramLogics(tid)}
            if traci.trafficlight.getProgram(tid) != "fixed":
                print("  [HATA] %s: baslangic programi fixed degil" % jid)
                ok = False
            for p in PROGRAMS:
                if p not in have:
                    print("  [HATA] %s: '%s' programi yuklenmedi" % (jid, p))
                    ok = False
                    continue
                traci.trafficlight.setProgram(tid, p)
                traci.simulationStep()
                if traci.trafficlight.getProgram(tid) != p:
                    print("  [HATA] %s: setProgram(%s) uygulanmadi" % (jid, p))
                    ok = False
            traci.trafficlight.setProgram(tid, "fixed")
        for _ in range(300):
            traci.simulationStep()
        for jid, d in detectors.items():
            veh = halting = 0
            jam = 0.0
            for did in d["main"] + d["side"]:
                veh += traci.lanearea.getLastStepVehicleNumber(did)
                halting += traci.lanearea.getLastStepHaltingNumber(did)
                jam += traci.lanearea.getJamLengthMeters(did)
            print("  %s: programlar tamam, %d dedektor okundu (arac=%d, duran=%d, kuyruk=%.0f m)"
                  % (jid, len(d["main"]) + len(d["side"]), veh, halting, jam))
    finally:
        traci.close()
    print("--check: %s" % ("BASARILI" if ok else "HATALI"))
    return ok


if __name__ == "__main__":
    main()
