## 5. Eşik (Threshold) Mantığı

Karar servisi, makine öğrenmesi kullanmadan, ölçülebilir bir göstergeye ve birkaç açık kurala dayanır. Bütün değerler koda gömülü değildir, `config/thresholds.yaml` dosyasından okunur.

### 5.1 Gösterge ve pencere

Karar, her kavşak için **10 saniyelik pencere ortalamalarıyla** verilir. Kullanılan ölçü, kavşakta durup bekleyen araç sayısıdır (`halting`):

- `hm`: ana yönde durup bekleyen araçların pencere ortalaması
- `hs`: yan yönlerde durup bekleyen araçların pencere ortalaması
- `total = hm + hs`: kavşağın yoğunluk göstergesi

Asıl tasarımda bu değerler Spark'ın `traffic.metrics` çıktısından (`avg_halting_main`, `avg_halting_side`) gelir. Karşılaştırma için karar servisi `traffic.raw` verisinden pencereyi kendisi de hesaplayabilir (`INPUT_MODE=raw`, bölüm 7.4).

### 5.2 Yoğunluk seviyesi ve histerezis

| Parametre | Değer | Anlamı |
|---|---|---|
| `high_on` | 10 | `total ≥ 10` olduğunda seviye **yüksek** olur |
| `high_off` | 6 | Seviye yüksekken `total < 6` olmadıkça yüksek kalır |
| `low_on` | 3 | `total ≤ 3` ise seviye **düşük** |
| — | — | Aradaki değerlerde seviye **orta** |

`high_on` (10) ile `high_off` (6) arasındaki boşluk **histerezis** oluşturur: gösterge eşik civarında dalgalandığında seviye sürekli değişmez.

### 5.3 Hedef plan

| Seviye | Hedef plan |
|---|---|
| Düşük | `fixed` |
| Orta | Mevcut plan korunur |
| Yüksek | `hm ≥ 1,5·hs` ve `hm ≥ 4` ise `main_priority`; `hs ≥ 1,5·hm` ve `hs ≥ 4` ise `side_priority`; ikisi de değilse `long_cycle` |

`direction_ratio = 1,5` ve `min_halting_for_direction = 4` ayarları, birkaç aracın yarattığı gürültüyle yön kararı verilmesini engeller. Yan yaklaşım detektörleri kısa olduğu için (J1'de 18 ve 21 m, J2'de 27 m) yan yöndeki duran araç sayıları küçük kalır. `min_halting_for_direction` bu yüzden düşük tutulmuştur.

### 5.4 Plan değişikliği için ek koşullar

Hedef plan mevcut plandan farklı olsa bile değişiklik hemen uygulanmaz:

| Kural | Değer | Amaç |
|---|---|---|
| Ardışık pencere | 3 pencere (30 sn) | Hedef plan 30 sn boyunca sürmeli |
| `fixed`'e dönüş | 9 pencere (90 sn) | Trafik biraz hafifleyince hemen sabit plana dönmek, ana yönde yeniden birikmeye yol açıyordu |
| Asgari kontrol aralığı | 120 sn | İki plan değişikliği arasında en az bu kadar süre geçmeli |

Bu üç kural birlikte planın sürekli gidip gelmesini (flapping) önler. Karar, yalnızca plan **değiştiğinde** `signal.decisions` topic'ine yazılır.

### 5.5 Değerlerin seçimi

İlk sürümde ardışık pencere sayısı 3, asgari aralık 60 sn idi ve `fixed`'e dönüş için ayrı bir kural yoktu. `surge` senaryosunda tek tohumla (tohum 1) yapılan denemede **84 karar** verildi ve plan sürekli `main_priority` ile `fixed` arasında gidip geldi (ortalama zaman kaybı 53,4 sn). `fixed`'e dönüş için 9 pencere ve 120 sn asgari aralık eklenince karar sayısı **5**'e, zaman kaybı **46,8 sn**'ye indi.

**Sınırlılık:** Bu ayar `surge` senaryosunun tek bir tohumuyla yapılmıştır, yani ayar ve değerlendirme aynı senaryoda yapılmıştır. Diğer senaryolar (`normal`, `lane_drop`, `direction_shift`) ve tohum 2–3 için ayrıca ayar yapılmamıştır. Eşikler bu yüzden "her senaryo için en iyi" değil, "makul ve kararlı" değerler olarak okunmalıdır.

### 5.6 Planın uygulanması

Karar servisi planı kendisi uygulamaz. Kararı `signal.decisions` topic'ine yazar, `sumo-runner` bu kararı okuyup `traci.trafficlight.setProgram` ile uygular ve `signal.applied` topic'ine bildirir. Böylece analiz katmanı (Spark), karar katmanı (karar servisi) ve uygulama katmanı (SUMO) ayrı tutulur.
