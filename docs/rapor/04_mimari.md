## 4. Yazılım Mimarisi

Sistem, Docker Compose ile tek komutla başlatılan yedi servisten oluşur. Simülasyon verisi Kafka üzerinden Spark'a akar. Spark'ın ürettiği göstergeleri ayrı bir karar servisi okur. Verilen kararlar yine Kafka üzerinden SUMO'ya geri döner. Bütün mesajlar ClickHouse'ta saklanır ve Grafana ile izlenir. Kontrol döngüsü böylece büyük veri hattının içinden kapanır.

### 4.1 Mimari ve veri akışı

```mermaid
flowchart LR
    OSM["OpenStreetMap<br/>(İzmit yol ağı)"] -->|netconvert| SUMO["sumo-runner<br/>SUMO + TraCI"]
    SUMO -->|traffic.raw| K[("Apache Kafka")]
    K -->|traffic.raw| SP["Spark Structured Streaming<br/>10 sn pencere"]
    SP -->|traffic.metrics| K
    K -->|traffic.metrics| DS["decision-service<br/>eşik + hysteresis"]
    DS -->|signal.decisions| K
    K -->|signal.decisions| SUMO
    SUMO -->|signal.applied| K
    K -->|4 topic| CH[("ClickHouse")]
    SP -.->|işlem metrikleri| CH
    CH --> G["Grafana<br/>dashboard"]
```

1. **sumo-runner**, SUMO simülasyonunu TraCI ile adım adım ilerletir. Her simülasyon saniyesinde üç kavşağın ölçümlerini (kuyruk uzunluğu, duran araç sayısı, bekleme süresi, hız, doluluk, aktif plan) `traffic.raw` topic'ine yazar.
2. **Spark**, `traffic.raw`'ı okur ve kavşak başına 10 saniyelik pencerelerde göstergeler hesaplar. Sonuçları `traffic.metrics` topic'ine yazar.
3. **decision-service**, `traffic.metrics`'i okur, eşik kurallarını uygular ve plan değişikliği gerekiyorsa `signal.decisions` topic'ine karar yazar.
4. **sumo-runner**, kendi koşusuna ait kararları okur, `traci.trafficlight.setProgram` ile uygular ve sonucu `signal.applied` topic'ine bildirir.
5. **ClickHouse**, dört topic'i Kafka motoru ve materialized view'lar ile kendiliğinden tablolara aktarır. **Grafana** bu tabloları canlı olarak gösterir.

### 4.2 Bileşenler

| Servis | Teknoloji ve sürüm | Görevi | Bellek sınırı |
|---|---|---|---|
| kafka | Apache Kafka 4.1.2 (KRaft modu, ZooKeeper'sız) | Mesaj kuyruğu, 4 topic × 3 bölüm | 1 GB |
| kafka-init | Kafka CLI | Açılışta topic'leri oluşturur, sonra kapanır | — |
| spark | Apache Spark 3.5.8, PySpark Structured Streaming | Pencere tabanlı gösterge hesabı | 2 GB |
| decision-service | Python 3.11, confluent-kafka | Eşik tabanlı plan kararı | 256 MB |
| sumo-runner | Python 3.11, Eclipse SUMO 1.29.0, TraCI | Simülasyon, ölçüm, kararı uygulama | 1 GB |
| clickhouse | ClickHouse 25.8 | Kalıcı depolama ve sorgu | 2 GB |
| grafana | Grafana 12.4 + ClickHouse eklentisi | Canlı dashboard | 512 MB |

### 4.3 Mesaj arayüzleri

Bütün mesajlar JSON biçimindedir. Mesaj anahtarı kavşak kimliğidir (`J1`, `J2`, `J3`). Böylece bir kavşağın mesajları her zaman aynı bölüme düşer ve sırası korunur. Alanların tam listesi `docs/interfaces.md` dosyasındadır.

| Topic | Üreten | Tüketen | İçerik |
|---|---|---|---|
| `traffic.raw` | sumo-runner | Spark, ClickHouse | Saniyelik kavşak ölçümü |
| `traffic.metrics` | Spark | decision-service, ClickHouse | 10 sn'lik pencere göstergeleri |
| `signal.decisions` | decision-service | sumo-runner, ClickHouse | Plan değişikliği kararı ve gerekçesi |
| `signal.applied` | sumo-runner | ClickHouse | Uygulanan plan |

Her mesaj iki tür zaman taşır. **Olay zamanı** (`event_ts_ms`, `decided_at_ms`, `applied_at_ms`) simülasyonun saatidir; pencereler ve grafikler bunu kullanır. **Duvar saati** (`t_produce_ms`, `t_spark_ms`, `t_decision_ms`, `t_applied_ms`) gerçek saattir; gecikmeler yalnızca bunların farkıyla hesaplanır. Uçtan uca gecikme = `t_applied_ms − t_produce_ref_ms`.

### 4.4 Akış işleme (Spark)

Spark işi olay zamanına göre çalışır:

| Ayar | Değer | Anlamı |
|---|---|---|
| Pencere | 10 sn (tumbling) | Her kavşak için 10 saniyelik özet |
| Watermark | 30 sn | Bu süreden geç gelen kayıtlar atılır |
| Tetikleme | 2 sn | Spark her 2 saniyede bir yeni veriyi işler |
| Çıktı modu | update | Değişen pencereler tekrar yazılır |

Her pencere için kavşak başına şu göstergeler hesaplanır: ortalama ve en büyük kuyruk uzunluğu, ortalama bekleme süresi, ortalama hız, doluluk, ana yön ve yan yolda duran ortalama araç sayısı (`avg_halting_main`, `avg_halting_side`), kayıt sayısı. Spark ayrıca her işlem turunun istatistiklerini (gelen ve işlenen kayıt/sn, tur süresi) ClickHouse'taki `stream_progress` tablosuna yazar. Bu tablo sistemin işleme kapasitesini ölçmek için kullanılır.

### 4.5 Karar servisi

Karar mantığı Spark'ın içinde değil, ayrı bir serviste çalışır. Servis `traffic.metrics`'i okur (`INPUT_MODE=metrics`), yani kararları Spark'ın hesapladığı göstergelere göre verir. Kavşak başına yoğunluk seviyesini (düşük / orta / yüksek) belirler. Ardışık pencere sayacı, hysteresis ve en kısa kontrol aralığı ile planların sürekli gidip gelmesini önler. Eşik değerleri koda gömülü değildir, `config/thresholds.yaml` dosyasından okunur. Ayrıntılar 5. bölümdedir.

### 4.6 Depolama (ClickHouse)

ClickHouse, her topic için bir Kafka motoru tablosu ve bir materialized view kullanır. Mesajlar ek bir servis olmadan kalıcı tablolara akar:

| Tablo | Kaynak | Not |
|---|---|---|
| `raw_events` | `traffic.raw` | Saniyelik ham ölçümler |
| `intersection_metrics` | `traffic.metrics` | ReplacingMergeTree: Spark aynı pencereyi güncellerse son hali kalır |
| `signal_decisions` | `signal.decisions` | Kararlar ve gerekçeleri |
| `signal_applied` | `signal.applied` | Uygulanan planlar |
| `stream_progress` | Spark (HTTP) | İşlem turu istatistikleri |

Tablolar, ClickHouse ilk açıldığında `infra/clickhouse/init/` altındaki SQL dosyalarıyla kendiliğinden oluşturulur.

### 4.7 Görselleştirme (Grafana)

"Trafik — Canlı Durum" dashboard'u ve ClickHouse veri kaynağı provisioning ile kendiliğinden kurulur. Dashboard 5 saniyede bir yenilenir ve şu panelleri içerir:

| Panel | Gösterdiği |
|---|---|
| Anlık kuyruk uzunluğu, ortalama bekleme süresi | Üç kavşağın son değerleri, renkli eşiklerle |
| Aktif sinyal planı | Her kavşakta şu an uygulanan plan |
| Kuyruk, bekleme, hız zaman grafikleri | 10 sn'lik pencere değerleri, kavşak başına bir çizgi |
| Pencere başına kayıt sayısı | Veri sürekliliği (her pencerede 10 kayıt beklenir) |
| Spark throughput | Saniyede gelen ve işlenen kayıt |
| Sinyal planı zaman çizelgesi | Kavşak başına hangi planın ne zaman uygulandığı |
| Son plan kararları | Karar zamanı, eski/yeni plan, yoğunluk, gerekçe |
| Uçtan uca gecikme | p50 / p95 / maks, ölçüm → plan uygulandı |
| Gecikme dökümü | Üretim → Spark → karar → uygulama aşamaları |

![Dashboard: kavşak durumu ve aktif plan](docs/rapor/img/dashboard_durum.png)

![Dashboard: plan zaman çizelgesi ve kararlar](docs/rapor/img/dashboard_kararlar.png)

![Dashboard: gecikme panelleri](docs/rapor/img/dashboard_gecikme.png)

### 4.8 Dağıtım ve yapılandırma

- Bütün sistem `docker compose up -d --build` komutuyla başlar.
- Servisler healthcheck ve `depends_on` koşullarıyla doğru sırada açılır: Kafka hazır → topic'ler oluşturulur → Spark ve ClickHouse → Grafana ve karar servisi → simülasyon.
- Bütün ayarlar (topic adları, Spark pencere ayarları, veritabanı bilgileri, senaryo, seed, mod, hız faktörü) `.env` dosyasından okunur, koda gömülü değildir. Örnek değerler `.env.example`'dadır.
- Servisler `restart: unless-stopped` ile çalışır ve bellek sınırları vardır. Kafka mesajları 24 saat saklar.

### 4.9 Kullanılan üçüncü taraf yazılımlar

| Yazılım | Sürüm | Kullanım |
|---|---|---|
| Eclipse SUMO, TraCI, sumolib | 1.29.0 | Trafik simülasyonu ve kontrolü |
| OpenStreetMap verisi | — | Yol ağı (© OpenStreetMap katkıcıları, ODbL) |
| Apache Kafka | 4.1.2 | Mesaj kuyruğu |
| Apache Spark (PySpark) + spark-sql-kafka | 3.5.8 | Akış işleme |
| ClickHouse | 25.8 | Veritabanı |
| Grafana + grafana-clickhouse-datasource | 12.4 | Dashboard |
| confluent-kafka (Python) | 2.16.2 | Kafka istemcisi |
| PyYAML | 6.0.3 | Yapılandırma dosyaları |
| pandas, matplotlib | 2.x, 3.x | Sonuç analizi ve grafikler |
| Docker, Docker Compose | — | Dağıtım |