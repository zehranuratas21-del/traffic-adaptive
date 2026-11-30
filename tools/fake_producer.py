"""Sahte kavşak verisi üreticisi.

SUMO tarafı hazır olana kadar traffic.raw topic'ine, ortak mesaj şemasına
uygun sahte ölçümler gönderir. Bütün ayarlar .env dosyasından okunur.

Çalıştırma (proje ana klasöründen):
    .venv\\Scripts\\python tools/fake_producer.py
"""
import json
import os
import random
import time

from confluent_kafka import Producer
from dotenv import load_dotenv

load_dotenv()

BOOTSTRAP = f"localhost:{os.getenv('KAFKA_HOST_PORT', '9094')}"
TOPIC = os.getenv("TOPIC_RAW", "traffic.raw")
INTERSECTIONS = os.getenv("FAKE_INTERSECTIONS", "J1,J2,J3").split(",")
SPEED_FACTOR = float(os.getenv("SPEED_FACTOR", "5"))
RUN_ID = os.getenv("FAKE_RUN_ID", "fake_run")


def make_record(intersection_id, sim_time, run_start_ms, queue):
    """Tek bir kavşak ölçümünü ortak şemaya uygun sözlük olarak üretir."""
    halting = max(0, int(queue / 7.5))  # yaklaşık 7,5 m'de bir duran araç
    return {
        "run_id": RUN_ID,
        "scenario": "fake",
        "mode": "fixed",
        "intersection_id": intersection_id,
        "sim_time": float(sim_time),
        "event_ts_ms": run_start_ms + int(sim_time * 1000),
        "t_produce_ms": int(time.time() * 1000),
        "active_program": "fixed",
        "queue_m": round(queue, 1),
        "halting": halting,
        "mean_speed": round(max(0.0, 13.9 - queue / 10 + random.uniform(-1, 1)), 2),
        "occupancy": round(min(100.0, queue / 1.5), 1),
        "waiting_s": round(halting * random.uniform(5, 20), 1),
        "vehicle_count": halting + random.randint(0, 8),
    }


def main():
    producer = Producer({"bootstrap.servers": BOOTSTRAP})
    run_start_ms = int(time.time() * 1000)
    queues = {j: random.uniform(5, 30) for j in INTERSECTIONS}
    sim_time = 0

    print(f"{BOOTSTRAP} adresine '{TOPIC}' topic'ine veri gönderiliyor. Durdurmak için Ctrl+C.")
    try:
        while True:
            for j in INTERSECTIONS:
                drift = random.uniform(-4, 4)
                # Her 10 dakikanın 2.-4. dakikası arasında ilk kavşakta yoğunluk artışı
                if j == INTERSECTIONS[0] and 120 <= sim_time % 600 < 240:
                    drift += 3
                queues[j] = min(150.0, max(0.0, queues[j] + drift))
                record = make_record(j, sim_time, run_start_ms, queues[j])
                producer.produce(TOPIC, key=j, value=json.dumps(record))
            producer.poll(0)

            if sim_time % 10 == 0:
                durum = "  ".join(f"{j}:{queues[j]:.0f}m" for j in INTERSECTIONS)
                print(f"sim_time={sim_time:>4}s  {durum}")

            sim_time += 1
            time.sleep(1 / SPEED_FACTOR)
    except KeyboardInterrupt:
        print("Durduruluyor...")
    finally:
        producer.flush(5)


if __name__ == "__main__":
    main()