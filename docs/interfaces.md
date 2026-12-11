# Arayüz Sözleşmesi (Kafka Topic'leri ve Mesaj Şemaları)

Servisler birbirleriyle yalnızca Kafka üzerinden konuşur. Bu dosya topic adlarını
ve her topic'teki mesajın alanlarını tanımlar. Bir alan değişirse bu dosya ve ilgili
tüm servisler (Spark şeması, ClickHouse tabloları) birlikte güncellenmelidir.

## Topic'ler

| Topic | Üreten → Tüketen | Key |
| --- | --- | --- |
| `traffic.raw` | sumo_runner → Spark, ClickHouse | `intersection_id` |
| `traffic.metrics` | Spark → karar servisi, ClickHouse | `intersection_id` |
| `signal.decisions` | karar servisi → sumo_runner, ClickHouse | `intersection_id` |
| `signal.applied` | sumo_runner → ClickHouse | `intersection_id` |

Topic adları `.env` dosyasındaki `TOPIC_RAW`, `TOPIC_METRICS`, `TOPIC_DECISIONS`,
`TOPIC_APPLIED` değişkenlerinden okunur.

## Zaman kuralları

- **Olay zamanı (`*_ms` alanları, `t_` ile başlamayanlar):** simülasyon zamanıdır.
  `event_ts_ms = koşu başlangıcı (epoch ms) + sim_time * 1000`.
  Grafik eksenleri ve pencereler bu zamanı kullanır.
- **Duvar saati (`t_` ile başlayan alanlar):** gecikme ölçümü içindir, `time.time() * 1000`
  ile alınır. Tüm servisler aynı makinede çalıştığı için saatler tutarlıdır.
- **Uçtan uca gecikme** = `t_applied_ms - t_produce_ref_ms`.

## 1. `traffic.raw` (her simülasyon saniyesi, her kavşak için bir mesaj)

| Alan | Tip | Açıklama |
| --- | --- | --- |
| `run_id` | string | Koşu kimliği, örn. `surge_adaptive_s2` |
| `scenario` | string | `normal`, `surge`, `lane_drop` ... |
| `mode` | string | `fixed` veya `adaptive` |
| `intersection_id` | string | Kavşak kimliği (SUMO TLS ID) |
| `sim_time` | float | Simülasyon zamanı (sn) |
| `event_ts_ms` | int | Olay zamanı (ms) |
| `t_produce_ms` | int | Mesajın üretildiği duvar saati (ms) |
| `active_program` | string | O anki sinyal programı |
| `queue_m` | float | Toplam kuyruk uzunluğu (m) |
| `halting` | int | Duran araç sayısı |
| `mean_speed` | float | Ortalama hız (m/s) |
| `occupancy` | float | Doluluk (%) |
| `waiting_s` | float | Toplam bekleme süresi (sn) |
| `vehicle_count` | int | Araç sayısı |

## 2. `traffic.metrics` (Spark, her pencere ve kavşak için)

| Alan | Tip | Açıklama |
| --- | --- | --- |
| `run_id`, `intersection_id` | string | |
| `window_start_ms`, `window_end_ms` | int | Pencere sınırları (olay zamanı, ms) |
| `avg_queue_m`, `max_queue_m` | float | Ortalama / maksimum kuyruk (m) |
| `avg_waiting_s` | float | Ortalama bekleme (sn) |
| `avg_speed` | float | Ortalama hız (m/s) |
| `avg_occupancy` | float | Ortalama doluluk (%) |
| `vehicle_count` | int | Penceredeki en yüksek araç sayısı |
| `record_count` | int | Penceredeki ölçüm sayısı (veri sürekliliği) |
| `max_t_produce_ms` | int | Penceredeki son ölçümün üretim saati (gecikme için) |
| `t_spark_ms` | int | Spark'ın satırı ürettiği duvar saati |

Not: Spark aynı pencereyi güncelleyerek birden fazla kez gönderebilir; tüketiciler
(`run_id`, `intersection_id`, `window_start_ms`) üçlüsüne göre son mesajı esas almalıdır.

## 3. `signal.decisions` (karar servisi, yalnızca plan değişikliğinde)

| Alan | Tip | Açıklama |
| --- | --- | --- |
| `run_id`, `intersection_id` | string | |
| `decided_at_ms` | int | Kararı tetikleyen pencerenin `window_end_ms` değeri (olay zamanı) |
| `old_program` | string | Önceki plan |
| `new_program` | string | Yeni plan |
| `density_level` | string | `low`, `medium`, `high` |
| `reason` | string | Kısa gerekçe, örn. `3 ardışık pencere high, kuyruk 92 m` |
| `t_produce_ref_ms` | int | Kararı tetikleyen penceredeki `max_t_produce_ms` |
| `t_decision_ms` | int | Kararın verildiği duvar saati |

## 4. `signal.applied` (sumo_runner, plan SUMO'da uygulandığında)

| Alan | Tip | Açıklama |
| --- | --- | --- |
| `run_id`, `intersection_id` | string | |
| `applied_at_ms` | int | Planın uygulandığı olay zamanı |
| `program` | string | Uygulanan plan |
| `sim_time` | float | Uygulama anındaki simülasyon zamanı (sn) |
| `t_produce_ref_ms` | int | Karardan aynen aktarılır |
| `t_decision_ms` | int | Karardan aynen aktarılır |
| `t_applied_ms` | int | `setProgram` çağrısından hemen sonraki duvar saati |