# Gerçek Zamanlı Büyük Veri Tabanlı Adaptif Trafik Sinyal Kontrol Sistemi

Gerçek bir kentsel yol ağındaki bağlantılı sinyalize kavşakları SUMO ile simüle eden,
trafik verisini Kafka ve Spark Structured Streaming ile gerçek zamanlı analiz eden ve
yoğunluk eşikleri aşıldığında önceden tanımlı sinyal planlarından uygun olanı devreye
alan prototip sistem. Makine öğrenmesi kullanılmaz; kontrol, ölçülebilir göstergelere
dayalı eşik kurallarıyla yapılır. Sistem, sabit zamanlı kontrol ile karşılaştırmalı
olarak değerlendirilir.

📄 **Proje raporu:** [RAPOR.md](RAPOR.md)

## Mimari ve veri akışı

```mermaid
flowchart LR
    OSM["OpenStreetMap<br/>gerçek yol ağı"] -->|netconvert| SUMO["sumo_runner<br/>SUMO + TraCI"]
    SUMO -->|traffic.raw| K[("Apache Kafka")]
    K -->|traffic.raw| SP["Spark Structured Streaming<br/>10 sn pencere"]
    SP -->|traffic.metrics| K
    K -->|traffic.metrics| DS["Karar servisi<br/>eşik + hysteresis"]
    DS -->|signal.decisions| K
    K -->|signal.decisions| SUMO
    SUMO -->|signal.applied| K
    K -->|"tüm topic'ler"| CH[("ClickHouse")]
    SP -.->|stream_progress| CH
    CH --> GF["Grafana<br/>canlı dashboard"]
```

1. **sumo_runner**, SUMO simülasyonunu TraCI ile adım adım çalıştırır; her saniye her kavşağın
   kuyruk, bekleme, hız ve doluluk ölçümlerini `traffic.raw` topic'ine yazar.
2. **Spark Structured Streaming**, bu akışı simülasyon zamanına göre 10 saniyelik pencerelerde
   kavşak bazında özetler ve `traffic.metrics` topic'ine yazar.
3. **Karar servisi** (Spark'tan ayrı bir servis) özetleri okur; yoğunluk düşük/orta/yüksek
   seviyelerine göre ardışık pencere, hysteresis ve minimum kontrol aralığı kurallarını uygular
   ve plan değişikliği kararını `signal.decisions` topic'ine yazar.
4. **sumo_runner** kararı `traci.trafficlight.setProgram` ile uygular ve `signal.applied`'a bildirir.
5. **ClickHouse** bütün topic'leri Kafka engine tabloları ile otomatik içe alır;
   **Grafana** bu verileri canlı dashboard'da gösterir.

Mesaj şemaları ve zaman kuralları: [`docs/interfaces.md`](docs/interfaces.md)

## Kullanılan teknolojiler

| Araç | Sürüm | Kullanım amacı |
| --- | --- | --- |
| SUMO + TraCI | 1.29.0 | Mikroskobik trafik simülasyonu, sinyal kontrolü |
| OpenStreetMap | - | Gerçek yol geometrisi |
| Apache Kafka (KRaft) | 4.1.2 | Gerçek zamanlı olay akışı |
| Apache Spark Structured Streaming | 3.5.8 | Pencere tabanlı akış analizi |
| ClickHouse | 25.8 | Analitik / zaman serisi saklama |
| Grafana | 12.4 | Gerçek zamanlı dashboard |
| Docker Compose | v2 | Servis orkestrasyonu |
| Python | 3.11 (servisler), 3.12 (analiz) | Servisler, test araçları, analiz |

Üçüncü taraf Python kütüphaneleri: `confluent-kafka`, `python-dotenv`, `pyspark`,
`pandas`, `matplotlib`. Grafana eklentisi: `grafana-clickhouse-datasource`.

## Klasör yapısı

```
traffic-adaptive/
├── docker-compose.yml        # tüm servisler
├── .env.example              # tüm ayarlar (kopyalanıp .env yapılır)
├── docs/                     # arayüz sözleşmesi, rapor notları
├── infra/
│   ├── clickhouse/init/      # tablo şemaları ve Kafka aktarımları (ilk açılışta çalışır)
│   └── grafana/provisioning/ # veri kaynağı ve dashboard (otomatik yüklenir)
├── services/
│   ├── spark_streaming/      # Spark işi + Dockerfile
│   ├── sumo_runner/          # SUMO + TraCI koşturucu
│   └── decision_service/     # eşik tabanlı karar servisi
├── sumo/                     # yol ağı, sinyal planları, senaryo üreticisi
├── config/                   # senaryolar, eşikler, kavşak tanımları
├── experiments/              # deney çalıştırıcı ve talep tarama script'leri
├── tools/                    # sahte veri üreticisi ve test araçları
├── analysis/                 # deney sonuçlarını özetleyen script'ler
└── results/                  # deney çıktıları (raw/ Git'e eklenmez)
```

## Gereksinimler

- **Docker Desktop** (Windows'ta WSL 2 ile) ve Docker Compose v2
- En az **8 GB RAM** (servislerin toplam bellek sınırı yaklaşık 6,8 GB; ölçülen kullanım ~2,8 GB)
- **Python 3.12** (yalnızca test araçları ve analiz için; servisler Docker içinde çalışır)
- İlk çalıştırmada imajları indirmek için internet bağlantısı

## Kurulum ve çalıştırma

```bash
git clone <repo-adresi>
cd traffic-adaptive

# Ayar dosyasını oluştur (Windows PowerShell: Copy-Item .env.example .env)
cp .env.example .env

# Tüm sistemi tek komutla başlat
docker compose up -d --build
```

İlk açılış birkaç dakika sürebilir. Servisler sırayla açılır:
Kafka → topic'lerin oluşturulması → Spark ve ClickHouse → Grafana.

```bash
docker compose ps        # kafka ve clickhouse "healthy" olmalı
```

| Servis | Adres | Not |
| --- | --- | --- |
| Grafana | http://localhost:3000 | kullanıcı `admin`, şifre `.env` içindeki `GRAFANA_ADMIN_PASSWORD` |
| ClickHouse (HTTP) | http://localhost:8123 | veritabanı `traffic` |
| Kafka (bilgisayardan) | `localhost:9094` | Docker içinden `kafka:9092` |

Dashboard: Grafana → **Dashboards → Trafik → Trafik — Canlı Durum**

## Sahte veriyle deneme (SUMO olmadan)

Sistemin altyapısını SUMO olmadan denemek için sahte kavşak verisi üretilebilir:

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    Linux/macOS: source .venv/bin/activate
python -m pip install -r tools/requirements.txt

python tools/fake_producer.py        # 3 sahte kavşak (J1-J3) için saniyelik veri
python tools/send_test_signals.py    # test amaçlı plan değişikliği mesajları
```

1-2 dakika içinde Grafana panelleri dolmaya başlar.

## Simülasyon ve deneyler

SUMO tarafının ayrıntıları (yol ağı, senaryolar, koşturucu, karar servisi, deney çalıştırıcı) `docs/simulation.md` dosyasında, eşiklerin gerekçesi `docs/threshold.md` dosyasındadır.

- **Yol ağı:** İzmit, Gazi Mustafa Kemal Bulvarı üzerinde üç ardışık sinyalize kavşak (OpenStreetMap).
- **Senaryolar** (`config/scenarios/`): `normal`, `surge` (ani talep artışı), `lane_drop` (şerit kapasitesi azalması) ve ek olarak `direction_shift` (talep yönü değişimi).
- **Kontrol modları:** `fixed` (sabit zamanlı), `adaptive` (karar servisi), ek karşılaştırma için sabit `main_priority`.

Deney tasarımı: 4 senaryo × 3 kontrol modu (`fixed`, `main_priority`, `adaptive`) × 3 seed = 36 koşu, her koşu 3600 sn simülasyon. Adaptif koşular iki varyantla yapılmıştır: karar servisinin ham veriyi okuduğu `raw` ve Spark göstergelerini kullandığı `metrics` (projenin asıl tasarımı). Her koşunun çıktısı `results/raw/<senaryo>_<mod>_s<seed>/` klasörüne yazılır.

Koşturmak için (SUMO bilgisayara kurulmaz, her şey Docker içinde çalışır):

    docker compose up -d --build
    docker compose stop decision-service sumo-runner
    python experiments/run_all.py --scenarios normal surge lane_drop direction_shift --modes fixed main_priority adaptive

Bu adım `raw` varyantını üretir (adaptif koşularda karar servisi ham veriyi okur). `run_adaptive_metrics.py` aynı `results/raw` klasörüne yazar ve adaptif koşuların üzerine yazar. Bu yüzden `raw` varyantını önce yedekleyin (Windows PowerShell: `Copy-Item -Recurse results\raw results\raw_rawmode`), sonra `metrics` koşularını yapın ve sonucu ayrı saklayın:

    cp -r results/raw results/raw_rawmode
    python experiments/run_adaptive_metrics.py
    cp -r results/raw results/raw_metrics

`run_adaptive_metrics.py` adaptif koşuları `metrics` varyantıyla yeniden koşar ve her koşudan önce Spark'ı yeniden başlatır (30 kat hızlı simülasyonda Spark'ın olay zamanı watermark'ı bir önceki koşuyla ilerlediği için sonraki koşunun verisi geç veri sayılıp atılır).

Sonuçları özetlemek ve grafik çizmek için:

    python -m pip install -r analysis/requirements.txt
    python analysis/summarize_runs.py --results-dir results/raw_metrics --out-dir results/summary_metrics
    python analysis/plot_results.py --summary-dir results/summary_metrics --runs-dir results/raw_metrics

Çıktılar: `runs.csv` (koşu başına metrikler), `scenario_mode_stats.csv` (senaryo × mod ortalama ve std), `comparison.csv` (sabit → adaptif yüzde iyileşme) ve `figures/` altındaki grafikler. `raw` varyantının özetleri `results/summary` klasöründedir (`--results-dir results/raw_rawmode --out-dir results/summary` ile üretilir). Sonuçların yorumu: [RAPOR.md](RAPOR.md), 7. bölüm.
Sahte veriyle denemek için: `python analysis/summarize_runs.py --demo`

## Ayarlar

Tüm ayarlar `.env` dosyasındadır; kod içine gömülü ayar yoktur. Önemli olanlar:

| Değişken | Varsayılan | Açıklama |
| --- | --- | --- |
| `TOPIC_RAW`, `TOPIC_METRICS`, `TOPIC_DECISIONS`, `TOPIC_APPLIED` | `traffic.raw` ... | Kafka topic adları |
| `SPARK_WINDOW_SECONDS` | 10 | Spark pencere süresi (sn) |
| `SPARK_WATERMARK_SECONDS` | 30 | Geç gelen veri toleransı (sn) |
| `SPARK_TRIGGER_SECONDS` | 2 | Spark işlem turu aralığı (sn) |
| `DECISION_INPUT_MODE` | metrics | Karar servisi girdisi: `metrics` (Spark göstergeleri) veya `raw` (ham veri) |
| `SPEED_FACTOR` | 1 | Simülasyon hızı (1 = gerçek zaman) |
| `MODE` | adaptive | `fixed` veya `adaptive` |

Not: ClickHouse'un Kafka aktarım tabloları (`infra/clickhouse/init/02_*.sql`, `04_*.sql`)
topic adlarını SQL içinde kullanır; topic adı değiştirilirse bu dosyalar da güncellenmelidir.

## Durdurma ve sıfırlama

```bash
docker compose down        # servisleri durdur (ClickHouse ve Grafana verisi korunur)
docker compose down -v     # verileri de sil; bir sonraki açılışta tablolar yeniden oluşur
```

## Sorun giderme

| Belirti | Çözüm |
| --- | --- |
| Grafana'da "Trafik" klasörü boş | `docker compose restart grafana` |
| ClickHouse'ta Kafka tabloları yok | `docker compose down -v` ve `docker compose up -d` (init script'leri yalnızca boş veritabanında çalışır) |
| Port kullanımda hatası | `.env` içinde `GRAFANA_PORT`, `CLICKHOUSE_HTTP_PORT` veya `KAFKA_HOST_PORT` değiştirilir |
| Paneller "No data" | Veri üreticisinin çalıştığından ve zaman aralığının "Last 15 minutes" olduğundan emin olun |
| Deney koşularında (`experiments/run_all.py`) kararlar iki kez uygulanıyor | `run_all.py` her koşu için kendi karar servisini başlatır. Önce `docker compose stop decision-service sumo-runner` çalıştırın; Kafka, Spark, ClickHouse ve Grafana açık kalsın |
| "Uçtan uca gecikme" paneli boş ya da negatif | `signal.applied` mesajında duvar saati alanı `t_applied_ms` yoksa ClickHouse 0 yazar. Bu alanı gönderen runner sürümüyle yeni bir koşu yapın |
| `SPEED_FACTOR > 1` iken bazı kararlar tabloda görünmüyor | Olay zamanı gerçek saatin ilerisine geçer. Grafana'da zaman aralığının bitişini ileri alın (ör. `now+30m`) ya da `SPEED_FACTOR=1` kullanın |

## Harita ve veri kaynağı

Yol ağı © OpenStreetMap katkıcıları (ODbL lisansı). Trafik talebi sentetik olarak,
tekrarlanabilir rastgele tohumlarla üretilmiştir.