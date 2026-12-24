<!-- Bu dosya tools/build_report.ps1 ile docs/rapor/ altindaki bolumlerden uretilir. Duzenlemeleri oradaki dosyalarda yapin. -->

# Gerçek Zamanlı Büyük Veri Tabanlı Adaptif Trafik Sinyal Kontrol Sistemi

**Yazılım Geliştirme Laboratuvarı-I — Proje 2 Raporu**
Kocaeli Üniversitesi, 2026–2027 Güz

## Özet

Sabit zamanlı trafik sinyalleri, gün içinde değişen ya da beklenmedik biçimde artan trafiğe uyum sağlayamaz. Bu projede, İzmit'te Gazi Mustafa Kemal Bulvarı üzerindeki birbirine bağlı üç ışıklı kavşak için gerçek zamanlı ve büyük veri tabanlı bir adaptif sinyal kontrol sistemi geliştirilmiştir. Kavşaklar OpenStreetMap verisinden SUMO'da modellenmiş, simülasyon ölçümleri Apache Kafka üzerinden Apache Spark Structured Streaming'e aktarılmıştır. Spark'ın 10 saniyelik pencerelerde hesapladığı göstergeleri ayrı bir karar servisi okuyarak eşik kurallarıyla sinyal planını değiştirmiş, kararlar Kafka üzerinden SUMO'ya geri gönderilmiştir. Bütün veriler ClickHouse'ta saklanmış ve Grafana ile canlı izlenmiştir. Sistem tek bir Docker Compose komutuyla başlatılabilmektedir.

Dört senaryoda (normal, ani talep artışı, şerit kapanması, yön değişimi) sabit zamanlı, ana yöne öncelikli sabit ve adaptif kontrol üçer seed ile karşılaştırılmıştır (toplam 36 koşu). Adaptif kontrol, ortalama bekleme süresini sabit zamanlı kontrole göre normal senaryoda %30,3, ani talep artışında %32,0 ve şerit kapanmasında %39,4 azaltmıştır. Yön değişimi senaryosunda anlamlı bir fark oluşmamıştır. Veri hattı hiç mesaj kaybetmemiş, bir ölçümden kararın kavşağa uygulanmasına kadar geçen süre yaklaşık 3 saniye olmuştur.

**Anahtar kelimeler:** adaptif trafik sinyal kontrolü, akış işleme, Apache Kafka, Apache Spark, SUMO, gerçek zamanlı sistemler

## İçindekiler

1. Problem Tanımı
2. Seçilen Konum
3. Veri ve Senaryo Hazırlama
4. Yazılım Mimarisi
5. Threshold Mantığı
6. Deneysel Tasarım
7. Sonuçlar
8. Tartışma
9. Kaynaklar

---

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

---

## 7. Sonuçlar

Adaptif kontrol, durağan talepli üç senaryoda (normal, ani talep artışı, şerit kapanması) ortalama bekleme süresini sabit zamanlı kontrole göre **%30–39** azalttı. Yönü değişen talepte (direction_shift) iki yöntem arasında anlamlı bir fark çıkmadı. Ağdan geçen araç sayısı (throughput) bütün senaryolarda aynı kaldı. Veri hattı hiç mesaj kaybetmedi ve bir kararın ölçümden uygulanmasına kadar geçen süre yaklaşık 3 saniye oldu.

Bütün değerler 3 seed'in ortalaması ± standart sapmasıdır. Her koşu 3600 sn simülasyon süresidir. Adaptif koşularda karar servisi Spark'ın göstergelerini kullanmıştır (`INPUT_MODE=metrics`). Koşu başına değerler `results/summary_metrics/runs.csv`, karşılaştırmalar `results/summary_metrics/comparison.csv` dosyasındadır.

### 7.1 Ölçütler

Trafik ölçütleri SUMO'nun her araç için yazdığı `tripinfo` çıktısından hesaplanmıştır:

| Ölçüt | Tanım |
|---|---|
| Ortalama bekleme süresi (sn) | Aracın hızı 0,1 m/sn'nin altındayken geçen toplam süre |
| Ortalama seyahat süresi (sn) | Aracın ağa girişinden çıkışına kadar geçen süre |
| Ortalama zaman kaybı (sn) | Serbest akış hızına göre kaybedilen süre |
| Araç başına duruş sayısı | Aracın kaç kez durduğu |
| Ortalama hız (m/sn) | Gidilen yol / seyahat süresi |
| Throughput (araç/sa) | Saatte ağdan çıkan araç sayısı |

### 7.2 Sabit zamanlı ve adaptif kontrol

**Tablo 7.1 — Ortalama bekleme süresi (sn)**

| Senaryo | Sabit zamanlı | Adaptif | İyileşme |
|---|---|---|---|
| normal | 32,25 ± 0,28 | 22,48 ± 0,88 | **%30,3** |
| surge (ani talep artışı) | 41,68 ± 0,51 | 28,33 ± 2,47 | **%32,0** |
| lane_drop (şerit kapanması) | 43,66 ± 1,61 | 26,47 ± 0,73 | **%39,4** |
| direction_shift (yön değişimi) | 25,39 ± 0,50 | 25,48 ± 1,38 | %−0,3 |

**Tablo 7.2 — Adaptif kontrolün sabit zamanlıya göre iyileşmesi (%)**

| Senaryo | Seyahat süresi | Zaman kaybı | Duruş sayısı | Ortalama hız | Throughput |
|---|---|---|---|---|---|
| normal | 9,1 | 21,3 | 12,0 | +4,1 | +0,3 |
| surge | 11,5 | 24,0 | 13,7 | +6,9 | +0,2 |
| lane_drop | 16,3 | 32,2 | 21,9 | +6,5 | +0,1 |
| direction_shift | −0,3 | −0,7 | −0,8 | +0,7 | −0,2 |

Pozitif değer adaptif kontrolün daha iyi olduğunu gösterir. En büyük kazanç kapasitenin düştüğü lane_drop senaryosunda görülüyor: sabit plan şerit kapanmasına uyum sağlayamıyor, adaptif kontrol ise kuyruk büyüyen kavşakta ana yöne daha fazla yeşil süre veriyor. Throughput'un değişmemesi beklenen bir sonuçtur: talep ağın kapasitesinin altında olduğu için aynı sayıda araç ağdan geçiyor, ama daha az bekleyerek.

![Senaryo ve moda göre ortalama bekleme süresi](results/summary_metrics/figures/avg_waiting_s.png)

![Adaptif kontrolün yüzde iyileşmesi](results/summary_metrics/figures/improvement.png)

### 7.3 Tek bir sabit planla karşılaştırma

Adaptif kontrolün kazancının yalnızca "ana yöne daha uzun yeşil" vermekten gelip gelmediğini anlamak için, ana yöne sürekli öncelik veren sabit bir plan (`main_priority`) da koşulmuştur.

**Tablo 7.3 — Ortalama bekleme süresi (sn), üç yöntem**

| Senaryo | Sabit zamanlı | main_priority (sabit) | Adaptif |
|---|---|---|---|
| normal | 32,25 | **20,36** | 22,48 |
| surge | 41,68 | **25,23** | 28,33 |
| lane_drop | 43,66 | **24,06** | 26,47 |
| direction_shift | **25,39** | 45,35 | 25,48 |

Ana yönün sürekli yoğun olduğu senaryolarda `main_priority` adaptif kontrolden %10–12 daha iyi, çünkü doğru planı baştan uyguluyor; adaptif kontrol ise yoğunluğu önce algılamak zorunda. Ancak talebin yönü değiştiğinde `main_priority` bekleme süresini sabit plana göre %79 artırıyor (25,39 → 45,35 sn). Adaptif kontrol hiçbir senaryoda sabit zamanlı planın anlamlı biçimde gerisine düşmüyor (en kötü durum direction_shift'te %−0,3). Yani tek bir sabit plan bilinen bir talep için en iyisi olabilir, ama talep değiştiğinde ciddi biçimde kötüleşir.

### 7.4 Karar girdisinin etkisi: ham veri ve Spark göstergeleri

Adaptif koşular iki kez yapılmıştır: karar servisinin doğrudan ham ölçümleri okuduğu (`raw`) ve Spark'ın 10 sn'lik pencere göstergelerini kullandığı (`metrics`) hâl. Projenin asıl tasarımı `metrics` hâlidir. `raw` hâli karşılaştırma içindir (sonuçlar `results/summary`).

**Tablo 7.4 — Adaptif kontrol: ortalama bekleme (sn), iyileşme ve ortalama karar sayısı**

| Senaryo | raw: bekleme | raw: iyileşme | raw: karar | metrics: bekleme | metrics: iyileşme | metrics: karar |
|---|---|---|---|---|---|---|
| normal | 22,29 | %30,9 | 9,3 | 22,48 | %30,3 | 3,7 |
| surge | 26,34 | %36,8 | 5,0 | 28,33 | %32,0 | 3,7 |
| lane_drop | 24,72 | %43,4 | 3,7 | 26,47 | %39,4 | 3,3 |
| direction_shift | 22,34 | %12,0 | 25,0 | 25,48 | %−0,3 | 11,3 |

Durağan senaryolarda iki hâl arasındaki fark birkaç puandır. direction_shift'te ise `raw` hâli %12 iyileşme sağlarken `metrics` hâlinin kazancı kayboluyor ve verilen karar sayısı yarıdan aza iniyor. Bunun nedeni 8. bölümde tartışılmaktadır.

### 7.5 Sistem performansı

Ölçümlerin ayrıntısı ve ölçüm sorguları `docs/system_metrics.md` ve `tools/system_metrics.sql` dosyalarındadır.

**Tablo 7.5 — Veri hattı ölçümleri (normal senaryo, adaptif, 900 sn, 10× hız)**

| Gösterge | Değer |
|---|---|
| Gönderilen / ClickHouse'a ulaşan ham mesaj | 2700 / 2700 (**kayıp yok**) |
| Spark gelen / işlenen kayıt | ort. 28,7 / 62,7 kayıt/sn |
| Spark işlem turu süresi (p50 / p95) | 0,88 / 1,67 sn (tetikleme aralığı 2 sn) |
| Toplam bellek kullanımı (7 servis) | ~2,8 GB |

**Tablo 7.6 — Gecikme dökümü (sn)**

| Aşama | p50 | p95 | Maks |
|---|---|---|---|
| Üretim → Spark | 1,04 | 1,93 | 2,13 |
| Ölçüm → Karar | 2,75 | 2,80 | 2,80 |
| Karar → Uygulama | 0,06 | 0,10 | 0,10 |
| **Uçtan uca** | **2,81** | **2,82** | **2,82** |

Bütün deney koşularında (12 adaptif koşu, 64 karar) ölçüm → karar gecikmesi p50 2,95 sn, p95 6,13 sn, en fazla 7,28 sn'dir. Gecikmenin neredeyse tamamı Spark'ın pencere ve tetikleme düzeninden gelir. SUMO'nun kararı uygulaması 0,1 sn'nin altındadır.

![Ölçüm → karar gecikmesi](results/summary_metrics/figures/decision_latency.png)

---

## 8. Tartışma

Sonuçlar, Spark göstergelerine dayalı adaptif kontrolün talebin yoğunlaştığı ya da kapasitenin düştüğü durumlarda sabit zamanlı kontrolden belirgin biçimde daha iyi olduğunu gösteriyor. Aynı sonuçlar, ölçümün karara dönüşme süresinin, talebin hızlı değiştiği durumlarda performansı doğrudan etkilediğini de ortaya koyuyor.

### 8.1 Yön değişiminde kazancın kaybolması

direction_shift senaryosunda adaptif kontrol, ham veriyle (`raw`) %12 iyileşme sağlarken Spark göstergeleriyle (`metrics`) sabit plandan farksız kaldı (Tablo 7.4). Verilen karar sayısı da 25'ten 11'e düştü.

İki hâlde de karar servisi aynı kuralları kullanır: 10 saniyelik pencereler, art arda 3 pencere şartı ve aynı kavşakta iki değişiklik arasında en az 120 sn. Fark, `metrics` hâlinde ölçümün karara ulaşmadan önce Spark'ın pencere ve tetikleme düzeninden geçmesidir. Ölçümden karara kadar geçen süre deneylerde p50 ~3 sn, p95 6,1 sn'dir (Bölüm 7.5). `raw` hâlinde ise karar, pencere kapanır kapanmaz verilir.

Deneyler gerçek saatten 30 kat hızlı koşulduğu için bu ~3 saniyelik gecikme simülasyon saatinde yaklaşık 90 saniyeye (p95'te ~3 dakikaya) karşılık gelir. Ardışık pencere şartı ve 120 saniyelik aralıkla birleşince, talebin yönündeki değişikliğe tepki simülasyonda birkaç dakika gecikir ve kazanç ortadan kalkar. Durağan senaryolarda yoğunluk uzun süre aynı kaldığı için aynı gecikme sonucu yalnızca birkaç puan etkiler.

Gerçek zamanlı (1×) çalışmada aynı gecikme simülasyon saatinde de ~3 saniyeye iner. Bu nedenle `metrics` hâlinin sonucunun `raw` hâline yaklaşması beklenir, ancak bu beklenti deneyle doğrulanmamıştır. Deneylerin daha düşük bir hız faktörüyle koşulması ya da Spark'ın tetikleme aralığının kısaltılması bu etkiyi azaltabilir.

### 8.2 Tek bir sabit planla karşılaştırma

Ana yöne sürekli öncelik veren `main_priority` planı, durağan senaryolarda adaptif kontrolden %10–12 daha iyi sonuç verdi (Tablo 7.3). Bu beklenen bir sonuçtur: talep önceden biliniyorsa en uygun plan baştan uygulanabilir, adaptif kontrol ise önce yoğunluğu algılamak zorundadır. Ancak talebin yönü değiştiğinde aynı plan bekleme süresini sabit zamanlı plana göre %79 artırdı. Bu senaryonun sabit önceliği zorlayacak biçimde kurgulandığı unutulmamalıdır (bkz. 8.4). Adaptif kontrol hiçbir senaryoda sabit zamanlı planın anlamlı biçimde gerisine düşmedi (en kötü durum direction_shift'te %−0,3). Bu, adaptif kontrolün asıl değerinin en iyi sonucu vermek değil, **bilinmeyen ya da değişen talebe karşı sağlam olmak** olduğunu gösteriyor. Uygulamada adaptif kontrolün, geçmiş veriye göre seçilmiş bir başlangıç planından başlaması iki yaklaşımın güçlü yanlarını birleştirebilir.

### 8.3 Olay zamanı ve hızlandırılmış simülasyon

Mesajların olay zamanı simülasyon saatine göre ilerlediği için, 30× hızlı bir koşu bittiğinde Spark'ın olay zamanı (ve watermark'ı) gerçek saatin çok ilerisinde kalır. Ardından başlayan bir koşunun verileri "geç gelmiş" sayılıp atılır. Bu nedenle deneylerde her koşudan önce Spark yeniden başlatıldı. Gerçek zamanlı (1×) çalışmada bu sorun oluşmaz. Gerçek bir sistemde ise olay zamanının saat senkronizasyonuna bağlı olduğu ve geç gelen verinin ayrıca ele alınması gerektiği unutulmamalıdır.

### 8.4 Sınırlılıklar

- Sonuçlar simülasyona dayanır. Trafik talebi gerçek sayımlardan değil, senaryo dosyalarındaki sentetik akışlardan üretilmiştir.
- Eşik değerleri surge senaryosunun tek bir seed'i üzerinde ayarlanmıştır. Ayar ve değerlendirme kısmen aynı veriye dayandığı için sonuçlar iyimser olabilir.
- direction_shift talebi, sabit `main_priority` planının zorlanacağı biçimde bilerek kalibre edilmiştir (`experiments/scan_shift.py`). Bu senaryo tipik bir trafik durumunu değil, bir stres testini temsil eder.
- Deneyler 30× hızda koşulmuştur. Bu, `metrics` hâlinde veri hattı gecikmesinin simülasyon saatindeki etkisini büyütür (bkz. 8.1).
- Ağ 3 ışıklı kavşaktan oluşur. Daha büyük ağlarda kavşaklar arası etkileşim farklı sonuçlar doğurabilir.
- Karar servisi önceden tanımlanmış sinyal planları arasında geçiş yapar. Faz sürelerini sürekli olarak optimize etmez.
- Her senaryo × mod için 3 seed koşulmuştur. Standart sapmalar küçük olsa da daha fazla tekrar sonuçların güvenilirliğini artırır.
- Sistem tek bir bilgisayarda (Spark `local[2]`) çalıştırılmıştır. Gerçek bir şehir ölçeğinde Kafka bölümleri ve Spark işçileri yatay olarak ölçeklenmelidir.

### 8.5 Sonuç

Bu projede SUMO simülasyonu, Kafka, Spark Structured Streaming, ClickHouse ve Grafana ile uçtan uca çalışan, tek komutla başlatılabilen bir adaptif trafik sinyal kontrol sistemi geliştirildi. Kararlar Spark'ın ürettiği göstergelerle ayrı bir serviste verildi ve ~3 saniyede kavşağa uygulandı. Adaptif kontrol, durağan yoğun talepte ortalama bekleme süresini %30–39 azalttı ve hiçbir senaryoda sabit zamanlı kontrolün anlamlı biçimde gerisine düşmedi. Yön değişimi senaryosu, hızlandırılmış deneylerde veri hattı gecikmesinin simülasyon saatinde büyüyerek tepkiyi geciktirdiğini gösterdi. Bu etkinin gerçek zamanlı koşularla ölçülmesi, sistemin değerlendirilmesinde bir sonraki adımdır.

---

## 9. Kaynaklar

1. P. A. Lopez vd., "Microscopic Traffic Simulation using SUMO", *IEEE Intelligent Transportation Systems Conference (ITSC)*, 2018.
2. F. V. Webster, "Traffic Signal Settings", *Road Research Technical Paper No. 39*, Road Research Laboratory, Londra, 1958.
3. Eclipse SUMO belgeleri — https://sumo.dlr.de/docs/
4. OpenStreetMap ve telif bilgisi (ODbL) — https://www.openstreetmap.org/copyright
5. Apache Kafka belgeleri — https://kafka.apache.org/documentation/
6. Apache Spark Structured Streaming Programming Guide — https://spark.apache.org/docs/latest/structured-streaming-programming-guide.html
7. ClickHouse belgeleri — https://clickhouse.com/docs
8. Grafana belgeleri — https://grafana.com/docs/grafana/latest/
9. Docker Compose belgeleri — https://docs.docker.com/compose/
