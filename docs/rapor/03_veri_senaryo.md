## 3. Veri ve Senaryo Hazırlama

Bu projede ölçülmüş trafik verisi yerine, aynı koşullarda tekrar üretilebilen **sentetik talep** kullanılmıştır. Böylece sabit zamanlı ve adaptif kontrol tam olarak aynı araç akışı altında karşılaştırılabilir.

### 3.1 Hazırlama süreci

1. **Yol ağı:** OpenStreetMap'ten alınan bölge `netconvert` ile SUMO ağına dönüştürülmüştür.
2. **Detektörler:** Her kavşakta ana ve yan yaklaşımlar için E2 detektörleri tanımlanmıştır (`config/intersections.yaml`). Kuyruk, duran araç sayısı, bekleme süresi, hız ve doluluk bunlardan ve araç durumundan okunur.
3. **Sinyal planları:** Her kavşakta dört plan vardır (`sumo/additional/tls_programs.add.xml`):

| Plan | Amaç |
|---|---|
| `fixed` | Sabit zamanlı taban plan (karşılaştırma tabanı) |
| `main_priority` | Ana yöne daha uzun yeşil |
| `side_priority` | Yan yönlere daha uzun yeşil |
| `long_cycle` | Her iki yön de yoğunken uzun çevrim |

4. **Talep tanımı:** Her senaryo bir YAML dosyasıyla tanımlanır (`config/scenarios/*.yaml`): hangi yaklaşımdan, hangi zaman aralığında, saatte kaç araç girer.
5. **Rota üretimi:** `sumo/make_scenario.py`, YAML dosyası ve rastgele tohumdan rota dosyasını üretir. **Aynı tohum her zaman birebir aynı rota dosyasını verir.** Bu, iki kontrol yönteminin aynı araç akışını görmesini sağlar.

### 3.2 Senaryolar

Proje tanımı en az bir normal ve iki yoğunluk/bozulma senaryosu ister. Burada üç zorunlu senaryo ve bir ek senaryo vardır. Her senaryo 3600 sn (1 saat) sürer.

| Senaryo | Tür | Tanım |
|---|---|---|
| `normal` | Normal | Ana yolda her iki yönde 650 araç/sa, yan yollarda 100–250 araç/sa |
| `surge` | Ani talep artışı | `normal` gibi başlar, ana yön talebi 900. saniyede 650'den 1300 araç/sa'e çıkar |
| `lane_drop` | Kapasite azalması | `normal` gibi, doğu yönü 1000 araç/sa; J2–J3 arasında sağ şerit 1200–2400 sn arası kapalı |
| `direction_shift` | Yön değişimi (ek) | İlk 1800 sn `normal`; sonra ana yön 350 araç/sa'e düşer, yan yollar ilk yarının 3 katına çıkar |

Her senaryo **3 farklı tohumla (1, 2, 3)** üretilir. Tohum, araçların kalkış zamanlarını ve rotalarını rastgele ama tekrarlanabilir biçimde belirler.

### 3.3 Senaryo kalibrasyonu

İki senaryonun şiddeti keyfi seçilmemiş, kısa taramalarla belirlenmiştir. Taramalar sabit zamanlı planla, tohum 1 ile yapılmıştır (zaman kaybı, sn).

**`lane_drop`: doğu yönü talebi.** Etki belirgin olmalı, ama ağ tıkanıp araç ışınlanmamalı (teleport).

| Doğu talebi (araç/sa) | Şerit kapalı | Şerit açık | Teleport |
|---|---|---|---|
| 650 | 51,1 | 50,0 | 0 |
| 800 | 57,0 | 51,6 | 0 |
| 900 | 64,0 | 53,9 | 0 |
| **1000** | **69,0** | **54,3** | **0** |
| 1100 | 76,9 | 55,3 | 0 |

**1000 araç/sa** seçilmiştir: etki belirgindir ve ağ kapanma bittikten sonra açık şerit düzeyine döner.

**`direction_shift`: ikinci yarı talebi.** Burada amaç, ana yöne sürekli öncelik veren sabit bir planın zorlanacağı bir rejim değişimi kurmaktır.

| Ana yön (2. yarı) | Yan çarpan | `fixed` | `main_priority` | Fark | Teleport |
|---|---|---|---|---|---|
| **350** | **3,0** | **46,1** | **70,4** | **+53%** | **0** |
| 300 | 3,0 | 45,5 | 70,6 | +55% | 0 |
| 300 | 3,5 | 47,0 | 88,8 | +89% | 0 |
| 250 | 3,5 | 46,0 | 88,1 | +91% | 0 |

**350 / ×3,0** seçilmiştir. Sabit plan bu talebi taşır (46 sn) ve teleport olmaz. ×3,5'lu çiftler ağı gereğinden fazla şişirdiği için seçilmemiştir. İlk deneme (350 / ×2,2) çok zayıf kaldı.

> **Not:** `direction_shift` talebi, sabit `main_priority` planının başarısız olacağı bir noktada **bilerek** kalibre edilmiştir. Bu senaryo adaptif kontrolün "rejim değişimine dayanıklılığını" göstermek için tasarlanmıştır. Diğer üç senaryoda böyle bir ayar yapılmamıştır.

### 3.4 Kullanılan veri kaynakları

| Veri | Kaynak |
|---|---|
| Yol ağı | OpenStreetMap (© OpenStreetMap katkıcıları, ODbL) |
| Trafik talebi | Sentetik, `config/scenarios/*.yaml` ve `sumo/make_scenario.py` ile üretildi |
| Sinyal planları, detektörler | Bu projede tanımlandı |
