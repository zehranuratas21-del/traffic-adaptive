# SUMO tarafı: simülasyon, koşturucu, karar servisi ve deneyler

Bu belge `sumo/`, `config/`, `services/sumo_runner/`, `services/decision_service/` ve `experiments/` klasörlerinin ne yaptığını ve nasıl çalıştırıldığını anlatır. Mesaj şemaları için `docs/interfaces.md`, eşiklerin gerekçesi için `docs/threshold.md` dosyasına bakın.

## 1. Genel bakış

- `sumo_runner`, SUMO simülasyonunu TraCI ile saniye saniye ilerletir. Her saniye her kavşak için kuyruk, bekleme, hız ve doluluk ölçümlerini `traffic.raw` konusuna yazar.
- `adaptive` modda `decision_service` bu ölçümlerden 10 sn'lik pencereler çıkarır, eşiklere göre bir sinyal planı önerir ve `signal.decisions` konusuna yazar. Koşturucu kararı `setProgram` ile uygular ve `signal.applied` konusuna bildirir.
- Her koşu `results/raw/<senaryo>_<mod>_s<seed>/` klasörüne `tripinfo.xml`, `summary.xml` ve `run_meta.json` yazar. Bu klasör Git'e eklenmez. Koşu kimliği (`run_id`) de aynı adı taşır.

## 2. Yol ağı ve kavşaklar

- İzmit, Gazi Mustafa Kemal Bulvarı üzerinde üç ardışık sinyalize kavşak (J1, J2, J3). J1-J2 arası 200 m, J2-J3 arası 433 m. Ana yol iki şeritlidir.
- Her kavşakta ana ve yan yaklaşımlar için E2 detektörleri vardır (`config/intersections.yaml`).
- Her kavşakta dört sinyal planı tanımlıdır (`sumo/additional/tls_programs.add.xml`): `fixed`, `main_priority`, `side_priority`, `long_cycle`. SUMO başlangıçta dosyada en son yüklenen planı etkinleştirdiği için `fixed` dosyaya en son yazılır.

## 3. Senaryolar

Senaryolar `config/scenarios/*.yaml` dosyalarında tanımlıdır ve `sumo/make_scenario.py` ile rota dosyasına çevrilir. Aynı tohum her zaman birebir aynı rota dosyasını üretir.

| Senaryo | Süre | Talep |
|---|---|---|
| `normal` | 3600 sn | Ana yönde her iki yönde 650 araç/saat, yan yollarda 100-250 araç/saat |
| `surge` | 3600 sn | `normal` gibi, ana yönde talep 900. saniyede 650'den 1300'e çıkar |
| `lane_drop` | 3600 sn | `normal` gibi, doğu yönü 1000 araç/saat; J2-J3 arasında sağ şerit 1200-2400 sn arası kapalı |
| `direction_shift` | 3600 sn | İlk yarı `normal`; ikinci yarıda ana yön 350 araç/saat, yan yollar ilk yarının 3 katı (ek senaryo) |

## 4. Kontrol modları

| Mod | Açıklama |
|---|---|
| `fixed` | Sabit zamanlı plan (karşılaştırma tabanı) |
| `adaptive` | Karar servisi planı eşiklere göre değiştirir |
| `main_priority` | Sabit, ana yöne öncelikli plan (ek karşılaştırma tabanı) |
| `side_priority`, `long_cycle` | Sabit planlar; karar servisi bunlara geçebilir, deneylerde tek başına koşturulmaz |

## 5. sumo_runner

`services/sumo_runner/runner.py`, `services/sumo_runner/Dockerfile` ile paketlenir. Ayarlar ortam değişkenlerindendir:

| Değişken | Açıklama |
|---|---|
| `SCENARIO`, `SEED` | Senaryo adı ve rastgele tohum |
| `MODE` | `fixed`, `adaptive`, `main_priority`, `side_priority` veya `long_cycle` |
| `SPEED_FACTOR` | 0 = olabildiğince hızlı, N = gerçek zamanın N katı |
| `KAFKA_ENABLED`, `KAFKA_BOOTSTRAP` | Kafka'ya yayın ve adres (Docker içinden `kafka:9092`, bilgisayardan `localhost:9094`) |
| `TOPIC_RAW`, `TOPIC_DECISIONS`, `TOPIC_APPLIED` | Konu adları |
| `REPO_ROOT`, `RESULTS_DIR`, `MAX_SIM_S` | Repo kökü, çıktı klasörü ve en fazla simülasyon süresi |

`traffic.raw` mesajlarına `docs/interfaces.md` sözleşmesindeki alanlara ek olarak altı isteğe bağlı yön alanı eklenir: `queue_main_m`, `queue_side_m`, `halting_main`, `halting_side`, `waiting_main_s`, `waiting_side_s`. Spark bunları yok sayar.

## 6. decision_service

`services/decision_service/service.py`, yalnızca `adaptive` koşuların mesajlarını işler. Eşikler `config/thresholds.yaml` dosyasından okunur (gerekçe: `docs/threshold.md`).

| Değişken | Açıklama |
|---|---|
| `INPUT_MODE` | `raw` (varsayılan, `traffic.raw`'dan pencereyi kendisi hesaplar) veya `metrics` (Spark'ın `traffic.metrics` çıktısı; `avg_halting_main` ve `avg_halting_side` alanları gerekir) |
| `KAFKA_BOOTSTRAP`, `GROUP_ID` | Kafka adresi ve tüketici grubu |
| `TOPIC_RAW`, `TOPIC_METRICS`, `TOPIC_DECISIONS` | Konu adları |
| `REPO_ROOT` | Repo kökü (Docker'da `/work`) |

## 7. Deneyler

`experiments/run_all.py` Windows'ta yalnızca Python standart kütüphanesi ve `docker` komutuyla çalışır. Rota üretimi, koşular ve karar servisinin başlatılması Docker içinde yapılır.

Zorunlu 18 koşu (3 senaryo x 2 mod x 3 tohum). Varsayılan modlara `main_priority` de dahil olduğu için modları belirtmek gerekir:

    python experiments/run_all.py --modes fixed adaptive

Ek koşular:

    python experiments/run_all.py --scenarios direction_shift
    python experiments/run_all.py --scenarios normal surge lane_drop direction_shift --only-summary

| Seçenek | Açıklama |
|---|---|
| `--scenarios`, `--seeds`, `--modes` | Koşulacak senaryolar, tohumlar (varsayılan 1 2 3) ve modlar |
| `--speed` | `SPEED_FACTOR` (varsayılan 30; bir koşu yaklaşık 2 dk sürer) |
| `--force` | Tamamlanmış koşuları da yeniden koşar |
| `--only-summary` | Koşu yapmadan `results/summary/all_modes_*.csv` tablolarını yeniden üretir |
| `--image`, `--decision-image`, `--network`, `--bootstrap` | İmaj adları (`sumo-runner:dev`, `decision-service:dev`), Docker ağı (`traffic-net`) ve Kafka adresi |

Tamamlanmış koşular (`run_meta.json` ve `tripinfo.xml` var) atlanır, yani yarıda kalan bir deney aynı komutla devam ettirilebilir. Koşular bittikten sonra özet için `analysis/summarize_runs.py` ve grafikler için `analysis/plot_results.py` kullanılır (komutlar README'dedir). `all_modes_*.csv` tabloları `main_priority` taban çizgisini de içerir.

## 8. Docker imajları

Sürümler sabittir (`latest` kullanılmaz): Python 3.11-slim, `eclipse-sumo`, `sumo-data`, `traci` ve `sumolib` 1.29.0, `confluent-kafka` 2.16.2, `PyYAML` 6.0.3. SUMO'nun pip paketi için `sumo-data==1.29.0` ayrıca sabitlenmelidir. Koşturucu logundaki `proj.db` uyarısı zararsızdır.

## 9. Bilinen sınırlamalar

- Yan yaklaşım detektörleri kısadır (J1 yan kollar 18 ve 21 m, J2 yan kol 27 m), yan yöndeki durma sayıları küçük kalır.
- Karar servisi varsayılan olarak `traffic.raw` okur (`traffic.metrics` değil), çünkü yön bazlı alanlar `traffic.metrics` çıktısında yoktur.
- Ana yönün baskın olduğu senaryolarda adaptif plan, sabit `main_priority` ile aynı seviyededir (bkz. `docs/threshold.md`). Adaptifliğin avantajı yön değişiminde ortaya çıkar.
