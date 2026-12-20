#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""sumo_runner: SUMO'yu TraCI ile surer, her sim saniyesinde her kavsak icin traffic.raw mesaji uretir,
adaptif modda signal.decisions mesajlarini uygular ve signal.applied mesaji yollar.

Tum ayarlar ortam degiskenlerinden okunur (hicbir sey koda gomulu degil):
  SCENARIO=normal|surge|lane_drop   SEED=1   MODE=fixed|adaptive   SPEED_FACTOR=1 (0 = en hizli)
  KAFKA_ENABLED=1                   KAFKA_BOOTSTRAP=kafka:9092
  TOPIC_RAW / TOPIC_DECISIONS / TOPIC_APPLIED
  REPO_ROOT=.   RESULTS_DIR=results/raw   MAX_SIM_S=(bos: senaryo suresi)
Cikti: results/raw/<run_id>/{tripinfo.xml, summary.xml, run_meta.json}, run_id = <senaryo>_<mod>_s<seed>
"""
import json
import os
import sys
import time
from pathlib import Path

import yaml

try:
    import traci
except ImportError:
    sys.exit("HATA: traci yok (pip install traci==1.29.0)")


def env(name, default=None, required=False):
    v = os.environ.get(name, default)
    if required and v in (None, ""):
        sys.exit("HATA: %s ortam degiskeni tanimli degil" % name)
    return v


class Bus:
    """Kafka'yi sarar. KAFKA_ENABLED=0 ise yalnizca sayar/ekrana ornek yazar (deneme icin)."""

    def __init__(self, enabled, bootstrap, run_id, mode, topics):
        self.enabled, self.topics, self.n_raw = enabled, topics, 0
        self.producer = self.consumer = None
        if not enabled:
            return
        from confluent_kafka import Consumer, Producer
        self.producer = Producer({"bootstrap.servers": bootstrap, "linger.ms": 20})
        if mode == "adaptive":
            self.consumer = Consumer({"bootstrap.servers": bootstrap, "group.id": "runner-" + run_id,
                                      "auto.offset.reset": "latest", "enable.auto.commit": True})
            self.consumer.subscribe([topics["decisions"]])
            end = time.time() + 15
            while not self.consumer.assignment() and time.time() < end:
                self.consumer.poll(0.2)       # atama gelsin ki erken kararlar kacmasin

    def send(self, topic, key, msg):
        if self.producer is not None:
            self.producer.produce(topic, key=key, value=json.dumps(msg, separators=(",", ":")))
            self.producer.poll(0)

    def decisions(self):
        out = []
        if self.consumer is None:
            return out
        while True:
            m = self.consumer.poll(0)
            if m is None:
                break
            if m.error():
                continue
            try:
                out.append(json.loads(m.value()))
            except ValueError:
                pass
        return out

    def close(self):
        if self.producer is not None:
            self.producer.flush(10)
        if self.consumer is not None:
            self.consumer.close()


def measure(det_groups, free_speed):
    """det_groups: {'main': [dedektor...], 'side': [...]} -> toplam ve yon bazli olcumler."""
    res, veh_ids = {}, {}
    for grp, dets in det_groups.items():
        q = h = n = 0
        occ = []
        spd_sum = 0.0
        ids = set()
        for d in dets:
            q += traci.lanearea.getJamLengthMeters(d)
            h += traci.lanearea.getLastStepHaltingNumber(d)
            c = traci.lanearea.getLastStepVehicleNumber(d)
            n += c
            if c:
                spd_sum += traci.lanearea.getLastStepMeanSpeed(d) * c
            occ.append(traci.lanearea.getLastStepOccupancy(d))
            ids.update(traci.lanearea.getLastStepVehicleIDs(d))
        wait = sum(traci.vehicle.getWaitingTime(v) for v in ids)
        res[grp] = dict(queue=q, halting=h, count=n, speed_sum=spd_sum, occ=occ, wait=wait)
    return res


def main():
    root = Path(env("REPO_ROOT", "."))
    scenario = env("SCENARIO", required=True)
    seed = int(env("SEED", "1"))
    mode = env("MODE", "fixed")
    static_progs = ("main_priority", "side_priority", "long_cycle")
    if mode not in ("fixed", "adaptive") + static_progs:
        sys.exit("HATA: MODE fixed, adaptive veya sabit program adi (%s) olmali" % ", ".join(static_progs))
    speed_factor = float(env("SPEED_FACTOR", "1"))
    run_id = "%s_%s_s%d" % (scenario, mode, seed)
    topics = {"raw": env("TOPIC_RAW", "traffic.raw"), "decisions": env("TOPIC_DECISIONS", "signal.decisions"),
              "applied": env("TOPIC_APPLIED", "signal.applied")}
    cfg = yaml.safe_load(open(root / "config" / "intersections.yaml", encoding="utf-8"))
    inter = cfg["intersections"]
    sumocfg = root / "sumo" / ("%s_s%d.sumocfg" % (scenario, seed))
    if not sumocfg.exists():
        sys.exit("HATA: %s yok. Once: python3 sumo/make_scenario.py config/scenarios/%s.yaml --seed %d"
                 % (sumocfg, scenario, seed))
    out = root / env("RESULTS_DIR", "results/raw") / run_id
    out.mkdir(parents=True, exist_ok=True)
    duration = None
    for line in open(sumocfg, encoding="utf-8"):
        if '<end value="' in line:
            duration = float(line.split('value="')[1].split('"')[0])
    max_sim = float(env("MAX_SIM_S", "") or duration or 3600)

    bus = Bus(env("KAFKA_ENABLED", "1") == "1", env("KAFKA_BOOTSTRAP", "kafka:9092"), run_id, mode, topics)
    traci.start(["sumo", "-c", str(sumocfg), "--seed", str(seed), "--no-step-log", "--no-warnings",
                 "--tripinfo-output", str(out / "tripinfo.xml"), "--summary-output", str(out / "summary.xml")])
    start_ms = int(time.time() * 1000)
    free = {}
    for jid, c in inter.items():
        lane = traci.lanearea.getLaneID(c["detectors"]["main"][0])
        free[jid] = traci.lane.getMaxSpeed(lane)
    if mode in static_progs:                  # karar vermeyen, tum kosu boyunca ayni programi kullanan taban
        for c in inter.values():
            traci.trafficlight.setProgram(c["tls_id"], mode)
    print("[runner] run_id=%s kafka=%s speed_factor=%g sure=%gs" % (run_id, bus.enabled, speed_factor, max_sim), flush=True)

    n_dec = 0
    step_wall = 1.0 / speed_factor if speed_factor > 0 else 0.0
    try:
        while traci.simulation.getTime() < max_sim:
            t0 = time.time()
            traci.simulationStep()
            sim = traci.simulation.getTime()
            ev = start_ms + int(sim * 1000)
            for d in bus.decisions():
                jid = d.get("intersection_id")
                if d.get("run_id") != run_id or jid not in inter:
                    continue
                tls, prog = inter[jid]["tls_id"], d.get("new_program")
                if prog and prog != traci.trafficlight.getProgram(tls):
                    traci.trafficlight.setProgram(tls, prog)
                    n_dec += 1
                    bus.send(topics["applied"], jid, {
                        "run_id": run_id, "intersection_id": jid, "applied_at_ms": ev, "program": prog,
                        "sim_time": sim, "t_produce_ref_ms": d.get("t_produce_ref_ms"),
                        "t_decision_ms": d.get("t_decision_ms"),
                        "t_applied_ms": int(time.time() * 1000)})
            for jid, c in inter.items():
                m = measure(c["detectors"], free[jid])
                tot_n = sum(g["count"] for g in m.values())
                occ = [x for g in m.values() for x in g["occ"]]
                spd = sum(g["speed_sum"] for g in m.values()) / tot_n if tot_n else free[jid]
                msg = {
                    "run_id": run_id, "scenario": scenario, "mode": mode, "intersection_id": jid,
                    "sim_time": sim, "event_ts_ms": ev, "t_produce_ms": int(time.time() * 1000),
                    "active_program": traci.trafficlight.getProgram(c["tls_id"]),
                    "queue_m": round(sum(g["queue"] for g in m.values()), 2),
                    "halting": sum(g["halting"] for g in m.values()),
                    "mean_speed": round(spd, 3),
                    "occupancy": round(sum(occ) / len(occ), 3) if occ else 0.0,
                    "waiting_s": round(sum(g["wait"] for g in m.values()), 1),
                    "vehicle_count": tot_n,
                    # arayuz sozlesmesine EKLENEN yon bazli alanlar (opsiyonel):
                    "queue_main_m": round(m["main"]["queue"], 2), "queue_side_m": round(m["side"]["queue"], 2),
                    "halting_main": m["main"]["halting"], "halting_side": m["side"]["halting"],
                    "waiting_main_s": round(m["main"]["wait"], 1), "waiting_side_s": round(m["side"]["wait"], 1),
                }
                bus.send(topics["raw"], jid, msg)
                bus.n_raw += 1
                if not bus.enabled and int(sim) % 300 == 0 and jid == "J1":
                    print("[ornek]", json.dumps(msg), flush=True)
            if step_wall:
                dt = step_wall - (time.time() - t0)
                if dt > 0:
                    time.sleep(dt)
    finally:
        traci.close()
        bus.close()
    json.dump({"run_id": run_id, "scenario": scenario, "mode": mode, "seed": seed, "speed_factor": speed_factor,
               "start_epoch_ms": start_ms, "sim_s": max_sim, "raw_messages": bus.n_raw, "decisions_applied": n_dec},
              open(out / "run_meta.json", "w"), indent=2)
    print("[runner] bitti: %d raw mesaj, %d karar uygulandi -> %s" % (bus.n_raw, n_dec, out), flush=True)


if __name__ == "__main__":
    main()
