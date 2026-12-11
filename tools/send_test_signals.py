"""Test için sahte plan değişikliği mesajları gönderir.

Karar servisi hazır olana kadar Grafana'daki plan zaman çizelgesini ve ClickHouse
aktarımını denemek içindir. Gönderilen gecikme değerleri GERÇEK ÖLÇÜM DEĞİLDİR.

Çalıştırma (proje ana klasöründen):
    python tools/send_test_signals.py
"""
import json
import os
import time

from confluent_kafka import Producer
from dotenv import load_dotenv

load_dotenv()

BOOTSTRAP = f"localhost:{os.getenv('KAFKA_HOST_PORT', '9094')}"
TOPIC_DECISIONS = os.getenv("TOPIC_DECISIONS", "signal.decisions")
TOPIC_APPLIED = os.getenv("TOPIC_APPLIED", "signal.applied")
RUN_ID = os.getenv("FAKE_RUN_ID", "fake_run")
WAIT_SECONDS = 20

# (kavşak, eski plan, yeni plan, yoğunluk, gerekçe)
STEPS = [
    ("J1", "fixed", "main_priority", "high", "3 ardışık pencere high (test)"),
    ("J2", "fixed", "side_priority", "high", "3 ardışık pencere high (test)"),
    ("J1", "main_priority", "fixed", "low", "yoğunluk düştü (test)"),
]


def now_ms():
    return int(time.time() * 1000)


def main():
    producer = Producer({"bootstrap.servers": BOOTSTRAP})
    for i, (junction, old, new, level, reason) in enumerate(STEPS):
        t_decision = now_ms()
        decision = {
            "run_id": RUN_ID,
            "intersection_id": junction,
            "decided_at_ms": t_decision,
            "old_program": old,
            "new_program": new,
            "density_level": level,
            "reason": reason,
            "t_produce_ref_ms": t_decision - 1500,  # sahte değer
            "t_decision_ms": t_decision,
        }
        producer.produce(TOPIC_DECISIONS, key=junction, value=json.dumps(decision))

        time.sleep(0.2)  # "SUMO'da uygulama" gecikmesi (sahte)
        t_applied = now_ms()
        applied = {
            "run_id": RUN_ID,
            "intersection_id": junction,
            "applied_at_ms": t_applied,
            "program": new,
            "sim_time": 0.0,
            "t_produce_ref_ms": decision["t_produce_ref_ms"],
            "t_decision_ms": t_decision,
            "t_applied_ms": t_applied,
        }
        producer.produce(TOPIC_APPLIED, key=junction, value=json.dumps(applied))
        producer.flush(5)
        print(f"{junction}: {old} -> {new} gönderildi")

        if i < len(STEPS) - 1:
            time.sleep(WAIT_SECONDS)

    print("Bitti.")


if __name__ == "__main__":
    main()