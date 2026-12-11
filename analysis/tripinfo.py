"""SUMO tripinfo çıktısını okuyup koşu başına trafik metriklerini hesaplar."""
import xml.etree.ElementTree as ET

import pandas as pd

# tripinfo.xml'den okunan alanlar ve tipleri
FIELDS = {
    "arrival": float,       # aracın hedefe vardığı simülasyon zamanı (sn)
    "duration": float,      # yolculuk süresi (sn)
    "routeLength": float,   # gidilen yol (m)
    "waitingTime": float,   # toplam bekleme (sn, hız < 0.1 m/s)
    "waitingCount": int,    # duruş sayısı
    "timeLoss": float,      # serbest akışa göre kayıp süre (sn)
}


def read_tripinfo(path):
    """tripinfo.xml dosyasını araç başına bir satır olacak şekilde tabloya çevirir."""
    rows = []
    for _, elem in ET.iterparse(path, events=("end",)):
        if elem.tag == "tripinfo":
            row = {"id": elem.get("id")}
            for name, cast in FIELDS.items():
                value = elem.get(name)
                row[name] = cast(float(value)) if value is not None else None
            rows.append(row)
            elem.clear()  # büyük dosyalarda belleği şişirmemek için
    return pd.DataFrame(rows)


def traffic_metrics(trips):
    """Bir koşunun trafik metriklerini hesaplar."""
    if trips.empty:
        return {"vehicles": 0}
    sim_hours = trips["arrival"].max() / 3600
    speed = trips["routeLength"] / trips["duration"].where(trips["duration"] > 0)
    return {
        "vehicles": len(trips),
        "avg_waiting_s": trips["waitingTime"].mean(),
        "avg_travel_time_s": trips["duration"].mean(),
        "avg_time_loss_s": trips["timeLoss"].mean(),
        "avg_stops": trips["waitingCount"].mean(),
        "avg_speed_ms": speed.mean(),
        "throughput_veh_h": len(trips) / sim_hours if sim_hours > 0 else 0,
    }