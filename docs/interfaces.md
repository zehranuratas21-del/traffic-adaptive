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
## Güncelleme: entegrasyon sonrası eklenen alanlar

### `traffic.raw` (sumo-runner) — opsiyonel alanlar

| Alan | Tip | Birim | Açıklama |
|---|---|---|---|
| `queue_main_m` | float | m | Ana yön (bulvar) kuyruk uzunluğu |
| `queue_side_m` | float | m | Yan yol kuyruk uzunluğu |
| `halting_main` | int | araç | Ana yönde duran araç sayısı |
| `halting_side` | int | araç | Yan yolda duran araç sayısı |
| `waiting_main_s` | float | s | Ana yön toplam bekleme süresi |
| `waiting_side_s` | float | s | Yan yol toplam bekleme süresi |

Bu alanlar yoksa (ör. sahte veri üreticisi) Spark ilgili sütunları boş (`null`) bırakır.

### `traffic.metrics` (Spark) — yeni göstergeler

| Alan | Tip | Açıklama |
|---|---|---|
| `avg_halting_main` | float | Pencere içinde ana yönde duran ortalama araç sayısı (2 basamak) |
| `avg_halting_side` | float | Pencere içinde yan yolda duran ortalama araç sayısı (2 basamak) |

Karar servisi `INPUT_MODE=metrics` iken yoğunluk seviyesini bu iki göstergeden hesaplar. Böylece kararlar ham veriden değil, Spark'ın ürettiği göstergelerden verilir.

### `signal.decisions` (decision-service)

| Alan | Saat türü | Açıklama |
|---|---|---|
| `run_id`, `intersection_id` | — | Koşu ve kavşak |
| `decided_at_ms` | olay zamanı | Kararın dayandığı pencerenin zamanı |
| `old_program`, `new_program` | — | Eski ve yeni sinyal planı |
| `density_level` | — | `low` / `medium` / `high` |
| `reason` | — | Kararın kısa açıklaması |
| `t_produce_ref_ms` | duvar saati | Kararın dayandığı ölçümün üretildiği an |
| `t_decision_ms` | duvar saati | Kararın verildiği an |

### `signal.applied` (sumo-runner)

| Alan | Saat türü | Açıklama |
|---|---|---|
| `run_id`, `intersection_id`, `program` | — | Uygulanan plan |
| `sim_time` | simülasyon | Planın uygulandığı simülasyon saniyesi |
| `applied_at_ms` | olay zamanı | Koşu başlangıcı + `sim_time` |
| `t_produce_ref_ms`, `t_decision_ms` | duvar saati | Karar mesajından aynen taşınır |
| `t_applied_ms` | duvar saati | Planın SUMO'ya uygulandığı an |

### Zaman kuralı (özet)

- `*_at_ms` alanları **olay zamanıdır**. Simülasyon hızlandırıldığında (`SPEED_FACTOR > 1`) gerçek saatin ilerisine geçer. Grafikler ve pencereler bunu kullanır.
- `t_*_ms` alanları **duvar saatidir**. Gecikmeler yalnızca bunların farkıyla hesaplanır:
  - Spark gecikmesi = `t_spark_ms − max_t_produce_ms`
  - Karar gecikmesi = `t_decision_ms − t_produce_ref_ms`
  - Uçtan uca gecikme = `t_applied_ms − t_produce_ref_ms`