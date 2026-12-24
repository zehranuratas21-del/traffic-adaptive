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