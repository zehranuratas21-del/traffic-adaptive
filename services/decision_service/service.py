#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""decision_service: olcumleri 10 sn'lik pencerelere toplar, esiklere gore sinyal plani onerir.

Girdi (INPUT_MODE):
  raw     (varsayilan) traffic.raw'i okur, pencereyi kendisi hesaplar (Spark'a bagimli degil)
  metrics traffic.metrics'i okur (Spark'in avg_halting_main / avg_halting_side alanlari varsa)
Cikti: signal.decisions (yalnizca plan degisince). Tum ayarlar config/thresholds.yaml ve ortam degiskenlerinde.
"""
import json
import os
import sys
import time
from pathlib import Path

import yaml


class Decider:
    """Saf karar mantigi (Kafka'siz, test edilebilir). Anahtar: (run_id, intersection_id)."""

    def __init__(self, th):
        self.th = th
        self.st = {}

    def _state(self, key):
        return self.st.setdefault(key, {"program": "fixed", "level": "low", "target": None, "count": 0,
                                        "last_change_ms": None, "win": None})

    def level(self, prev, total):
        d = self.th["density"]
        if prev == "high":
            return "high" if total >= d["high_off"] else ("low" if total <= d["low_on"] else "medium")
        if total >= d["high_on"]:
            return "high"
        return "low" if total <= d["low_on"] else "medium"

    def target(self, level, hm, hs, cur):
        r, mn = self.th["direction_ratio"], self.th["min_halting_for_direction"]
        if level == "low":
            return "fixed"
        if level == "medium":
            return cur
        if hm >= r * hs and hm >= mn:
            return "main_priority"
        if hs >= r * hm and hs >= mn:
            return "side_priority"
        return "long_cycle"

    def feed(self, key, win_start_ms, vals, active_program=None):
        """vals: {'hm','hs','t_produce_ms'} ya da toplanacak ham olcum. Kapanan pencere icin karar dondurur."""
        s = self._state(key)
        out = None
        if active_program:
            s["program"] = active_program
        w = s["win"]
        if w is not None and win_start_ms > w["start"]:
            out = self._close(key, s, w)
            w = None
        if w is None:
            w = s["win"] = {"start": win_start_ms, "n": 0, "hm": 0.0, "hs": 0.0, "tp": 0}
        w["n"] += 1
        w["hm"] += vals["hm"]
        w["hs"] += vals["hs"]
        w["tp"] = max(w["tp"], vals.get("t_produce_ms", 0))
        return out

    def _close(self, key, s, w):
        hm, hs = w["hm"] / w["n"], w["hs"] / w["n"]
        total = hm + hs
        s["level"] = self.level(s["level"], total)
        tgt = self.target(s["level"], hm, hs, s["program"])
        end_ms = w["start"] + int(self.th["window_s"] * 1000)
        if tgt == s["program"]:
            s["target"], s["count"] = None, 0
            return None
        if tgt == s["target"]:
            s["count"] += 1
        else:
            s["target"], s["count"] = tgt, 1
        need = self.th["consecutive_windows"]
        if tgt == "fixed":
            need = self.th.get("consecutive_windows_to_fixed", need)
        if s["count"] < need:
            return None
        if s["last_change_ms"] is not None and end_ms - s["last_change_ms"] < self.th["min_interval_s"] * 1000:
            return None
        old = s["program"]
        s["program"], s["last_change_ms"], s["target"], s["count"] = tgt, end_ms, None, 0
        return {"run_id": key[0], "intersection_id": key[1], "decided_at_ms": end_ms, "old_program": old,
                "new_program": tgt, "density_level": s["level"],
                "reason": "%d ardisik pencere %s, duran ana %.1f / yan %.1f" % (
                    need, s["level"], hm, hs),
                "t_produce_ref_ms": w["tp"]}


def load_thresholds(root):
    return yaml.safe_load(open(Path(root) / "config" / "thresholds.yaml", encoding="utf-8"))


def main():
    from confluent_kafka import Consumer, Producer
    root = os.environ.get("REPO_ROOT", ".")
    th = load_thresholds(root)
    bootstrap = os.environ.get("KAFKA_BOOTSTRAP", "kafka:9092")
    mode = os.environ.get("INPUT_MODE", "raw")
    t_in = os.environ.get("TOPIC_RAW", "traffic.raw") if mode == "raw" else os.environ.get("TOPIC_METRICS", "traffic.metrics")
    t_out = os.environ.get("TOPIC_DECISIONS", "signal.decisions")
    dec = Decider(th)
    cons = Consumer({"bootstrap.servers": bootstrap, "group.id": os.environ.get("GROUP_ID", "decision-service"),
                     "auto.offset.reset": "latest"})
    cons.subscribe([t_in])
    prod = Producer({"bootstrap.servers": bootstrap, "linger.ms": 5})
    win_ms = int(th["window_s"] * 1000)
    print("[decision] girdi=%s (%s) cikti=%s esikler=%s" % (t_in, mode, t_out, json.dumps(th)), flush=True)
    while True:
        m = cons.poll(0.5)
        if m is None or m.error():
            continue
        try:
            d = json.loads(m.value())
        except ValueError:
            continue
        if mode == "raw":
            if d.get("mode") != "adaptive":
                continue
            ws = (int(d["event_ts_ms"]) // win_ms) * win_ms
            vals = {"hm": d.get("halting_main", d.get("halting", 0) / 2.0), "hs": d.get("halting_side", d.get("halting", 0) / 2.0),
                    "t_produce_ms": d.get("t_produce_ms", 0)}
            prog = d.get("active_program")
        else:
            if "avg_halting_main" not in d or not str(d.get("run_id", "")).count("_adaptive_"):
                continue
            ws = int(d["window_start_ms"])
            vals = {"hm": d["avg_halting_main"], "hs": d["avg_halting_side"], "t_produce_ms": d.get("max_t_produce_ms", 0)}
            prog = None
        out = dec.feed((d["run_id"], d["intersection_id"]), ws, vals, prog)
        if out:
            out["t_decision_ms"] = int(time.time() * 1000)
            prod.produce(t_out, key=out["intersection_id"], value=json.dumps(out, separators=(",", ":")))
            prod.poll(0)
            print("[karar]", json.dumps(out), flush=True)


if __name__ == "__main__":
    main()
