# Sistem metrikleri

Bu belge veri hattının bir koşu boyunca ölçülen performansını özetler. Değerler `tools/system_metrics.sql` sorgularıyla ClickHouse'tan, kaynak kullanımı `docker stats` ile alınmıştır.

## Ölçüm koşulları

| Ayar | Değer |
|---|---|
| Koşu | `normal_adaptive_s7` (normal senaryo, adaptif mod, seed 7) |
| Simülasyon süresi | 900 sn, `SPEED_FACTOR=10` (~90 sn gerçek süre) |
| Kavşak sayısı | 3 (J1, J2, J3) |
| Karar servisi girdisi | `INPUT_MODE=metrics` (Spark göstergeleri) |
| Spark | 10 sn pencere, 30 sn watermark, 2 sn tetikleme, `local[2]` |
| Donanım | Windows 11 dizüstü, 24 GB RAM, Docker Desktop (WSL 2) |
| Tarih | 21 Aralık 2026 |

## Veri sürekliliği

| Gösterge | Değer |
|---|---|
| Runner'ın gönderdiği ham mesaj | 2700 (kavşak başına 900) |
| ClickHouse'a ulaşan ham mesaj | 2700 (kavşak başına 900) — **kayıp yok** |
| Spark pencere sayısı | 273 |
| Pencere başına kayıt | en fazla 10, en az 2 |
| Eksik pencere | 6 (her kavşağın koşu başındaki ve sonundaki kısmi pencere) |

## Spark işleme kapasitesi

| Gösterge | Değer |
|---|---|
| Veri içeren işlem turu | 47 |
| Ortalama gelen kayıt | 28,7 kayıt/sn |
| Ortalama işlenen kayıt | 62,7 kayıt/sn |
| En yüksek işlenen kayıt | 84,6 kayıt/sn |
| İşlem turu süresi (p50 / p95) | 0,88 sn / 1,67 sn |

İşlem turu süresi p95'te bile 2 sn'lik tetikleme aralığının altında kalıyor. Spark gelen veriye yetişiyor, işlem gecikmesi birikmiyor.

## Gecikme dökümü

| Aşama | p50 (sn) | p95 (sn) | Maks (sn) | Örnek |
|---|---|---|---|---|
| 1. Üretim → Spark | 1,04 | 1,93 | 2,13 | 273 pencere |
| 2. Ölçüm → Karar | 2,75 | 2,80 | 2,80 | 4 karar |
| 3. Karar → Uygulama | 0,06 | 0,10 | 0,10 | 4 karar |
| **Uçtan uca (ölçüm → uygulama)** | **2,81** | **2,82** | **2,82** | 4 karar |

Gecikmenin büyük kısmı Spark'ın pencere ve tetikleme düzeninden geliyor. SUMO'nun kararı uygulaması 0,1 sn'nin altında. 2. aşama 1. aşamayı da kapsar.

Bütün deney koşularında (12 adaptif koşu, 64 karar) ölçüm → karar gecikmesi: p50 2,95 sn, p95 6,13 sn, maks 7,28 sn (`results/summary_metrics/figures/decision_latency.png`).

## Kaynak kullanımı

`docker stats` iki kez, koşu sırasında 20 sn arayla ölçüldü. CPU yüzdesi tek çekirdeğe göredir (100 % = 1 çekirdek).

| Servis | CPU (koşu sırasında) | Bellek (koşu sırasında) | Bellek (boşta) | Bellek sınırı |
|---|---|---|---|---|
| spark | 29–72 % | 1,04–1,06 GB | ~480 MB | 2 GB |
| clickhouse | 11–26 % | 890–920 MB | 870–950 MB | 2 GB |
| kafka | 5–7 % | ~530 MB | ~550 MB | 1 GB |
| sumo-runner | 24–26 % | ~60 MB | — | 1 GB |
| grafana | < 1 % | ~205 MB | ~205 MB | 512 MB |
| decision-service | ~0,1 % | ~29 MB | ~26 MB | 256 MB |
| **Toplam** | | **~2,8 GB** | | |

Bütün servisler bellek sınırlarının altında çalışıyor. En çok kaynak kullanan servis Spark.

## Gözlem: art arda hızlandırılmış koşular

Olay zamanı, koşunun başlangıç anı ile simülasyon saatinin toplamıdır. `SPEED_FACTOR > 1` iken olay zamanı gerçek saatin ilerisine geçer ve Spark'ın watermark'ı da ileri kayar. Spark yeniden başlatılmadan hemen ardından başka bir koşu yapılırsa, yeni koşunun ilk verileri "geç gelmiş" sayılıp atılır. Bir denemede aynı `run_id` ile art arda iki koşu yapıldığında 540 yerine 309 pencere oluştu. Bu yüzden deneylerde her koşudan önce `docker compose up -d --force-recreate spark` çalıştırılır (`experiments/run_adaptive_metrics.py`).

## Ölçümü tekrarlama

```
docker compose up -d --force-recreate spark
docker compose run -d --rm -e SEED=7 -e SPEED_FACTOR=10 -e MAX_SIM_S=900 sumo-runner
docker stats --no-stream
Get-Content -Raw tools/system_metrics.sql | docker exec -i clickhouse clickhouse-client --user traffic --password change_me --multiquery --param_run=normal_adaptive_s7
```