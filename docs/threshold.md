# Eşikler ve karar kuralları

Bu belge `services/decision_service` içindeki karar mantığının ve `config/thresholds.yaml` değerlerinin gerekçesini anlatır. Tüm değerler koda gömülü değildir; `config/thresholds.yaml` dosyasından okunur.

## 1. Girdi ve pencere

- Karar servisi her kavşak için ölçümleri **10 sn'lik pencerelerde** (`window_s`) toplar ve pencere ortalamasıyla çalışır.
- Kullanılan ölçü, kavşaktaki **durup bekleyen araç sayısıdır** (`halting`). Ana yön (`hm`) ve yan yön (`hs`) ayrı hesaplanır, toplamları kavşağın yoğunluk göstergesidir (`total = hm + hs`).
- Varsayılan girdi `traffic.raw`'dır (`INPUT_MODE=raw`): servis pencereyi kendisi hesaplar. `INPUT_MODE=metrics` ile Spark'ın `traffic.metrics` çıktısı da okunabilir, ancak bunun için `avg_halting_main` ve `avg_halting_side` alanları gerekir (bkz. bölüm 6).
- Servis yalnızca `mode == "adaptive"` koşularını işler. Karar yalnızca plan **değişince** `signal.decisions` konusuna yazılır.

## 2. Yoğunluk seviyesi (histerezis)

| Değer | Anlamı |
|---|---|
| `high_on: 10` | `total >= 10` ise seviye **high**'a geçer |
| `high_off: 6` | seviye high iken `total < 6` olmadıkça high kalır |
| `low_on: 3` | `total <= 3` ise seviye **low** |
| arası | **medium** |

`high_on` ile `high_off` arasındaki boşluk (histerezis), göstergenin eşik civarında dalgalanırken seviyenin sürekli değişmesini önler.

## 3. Hedef plan

| Seviye | Hedef plan |
|---|---|
| low | `fixed` |
| medium | mevcut plan korunur |
| high | `hm >= 1.5 * hs` ve `hm >= 4` ise `main_priority`; `hs >= 1.5 * hm` ve `hs >= 4` ise `side_priority`; ikisi de değilse `long_cycle` |

`direction_ratio: 1.5` ve `min_halting_for_direction: 4` ayarları, birkaç aracın oluşturduğu gürültüyle yön kararı verilmesini engeller. Yan yaklaşım detektörleri kısadır (J1 yan kollarda 18 ve 21 m, J2 yan kolda 27 m), bu yüzden yan yöndeki durma sayıları küçük kalır. `min_halting_for_direction` bu yüzden düşük tutulmuştur.

## 4. Plan değişikliği için ek koşullar

Hedef plan mevcut plandan farklı olsa bile değişiklik hemen uygulanmaz:

- **Ardışık pencere:** aynı hedef `consecutive_windows: 3` pencere (30 sn) boyunca sürmelidir.
- **`fixed`'e dönüş daha yavaştır:** `consecutive_windows_to_fixed: 9` (90 sn). Trafik biraz hafifleyince hemen sabit plana dönmek, ana yönde yeniden birikmeye yol açıyordu.
- **Asgari aralık:** iki plan değişikliği arasında en az `min_interval_s: 120` sn geçmelidir.

Bu üç kural birlikte planın bir yönden diğerine sürekli gidip gelmesini (flapping) engeller.

### Bu değerler nasıl seçildi

İlk sürümde (`consecutive_windows: 3`, asgari aralık 60 sn, `fixed`'e dönüş için ayrı kural yok) `surge` senaryosunda tek seed (seed 1) ile **84 karar** verildi ve ortalama zaman kaybı 53,4 sn oldu. Plan sürekli main ↔ fixed arasında gidip geliyordu. `fixed`'e dönüş için 9 pencere ve 120 sn asgari aralık eklenince karar sayısı **5**'e, zaman kaybı **46,8 sn**'ye indi.

Sınırlılık: bu ayar `surge` senaryosunun tek bir seed'i ile yapılmıştır, yani ayar ve değerlendirme aynı senaryoda yapılmıştır. Diğer senaryolar (`normal`, `lane_drop`, `direction_shift`) ve seed 2–3 ayrıca ayar yapılmadan koşturulmuştur.

## 5. Sonuçlar (3 seed ortalaması, zaman kaybı sn)

| Senaryo | `fixed` | adaptif | sabit `main_priority` |
|---|---|---|---|
| normal | 50,3 | 39,2 (−22%) | 37,1 (−26%) |
| surge | 64,4 | 46,4 (−28%) | 45,1 (−30%) |
| lane_drop | 69,6 | 45,0 (−35%) | 44,1 (−37%) |
| direction_shift | 45,0 | 41,5 (−8%) | 71,7 (+59%) |

`direction_shift` için p95 seyahat süresi kaybı: `fixed` 94,0 sn, adaptif 82,4 sn, sabit `main_priority` 256,4 sn.

### Dürüst değerlendirme

- Adaptif plan dört senaryonun hepsinde sabit `fixed` planından iyidir.
- Ana yönün baskın olduğu üç senaryoda (normal, surge, lane_drop) adaptif plan, **sabit `main_priority` ile aynı seviyededir, hatta %1–6 daha kötüdür.** Bu senaryolardaki kazancın büyük kısmı, ana yöne daha fazla yeşil verilmesinden gelir, adaptifliğin kendisinden değil.
- Adaptifliğin değeri, talebin yönü değiştiğinde ortaya çıkar. `direction_shift` senaryosunda ilk yarı ana yön, ikinci yarı yan yönler baskındır. Sabit `main_priority` ikinci yarıda çöker (p95 256 sn), adaptif plan ise her iki rejimde de makul kalır. Adaptif plan bu senaryoda yarıların her birindeki en iyi sabit planı da geçmez; avantajı **iki rejimde de kötü olmamasıdır**.
- `direction_shift` senaryosunun talebi, sabit `main_priority`'nin başarısız olacağı bir noktada bilerek kalibre edilmiştir (bölüm 7).

## 6. Arayüz notu

Arayüz sözleşmesindeki (`docs/interfaces.md`) `traffic.raw` alanlarına ek olarak koşturucu altı isteğe bağlı yön alanı yayımlar: `queue_main_m`, `queue_side_m`, `halting_main`, `halting_side`, `waiting_main_s`, `waiting_side_s`. Spark bu alanları yok sayar. `INPUT_MODE=metrics` kullanılacaksa `traffic.metrics` çıktısına `avg_halting_main` ve `avg_halting_side` eklenmelidir.

## 7. Senaryo kalibrasyonları

### lane_drop (şerit kapanması)

Kapanma: `171298028#3..#5` kenarlarında sağ şerit (şerit 0), 1200–2400 sn arası. Doğu yönü talebi, kapalı şeritle açık şeridin farkı belirgin ama sistem tıkanmadan toparlanacak şekilde seçildi (sabit program, seed 1, zaman kaybı sn):

| Doğu talebi (araç/saat) | şerit kapalı | şerit açık | teleport |
|---|---|---|---|
| 650 | 51,1 | 50,0 | 0 |
| 800 | 57,0 | 51,6 | 0 |
| 900 | 64,0 | 53,9 | 0 |
| 1000 | 69,0 | 54,3 | 0 |
| 1100 | 76,9 | 55,3 | 0 |

**1000 araç/saat** seçildi: etki belirgin ve ağ kapanma bittikten sonra 3000. saniyeye kadar açık şerit seviyesine döner. Tarama: `python3 experiments/scan_lane_drop.py 650 800 900 1000 1100`.

### direction_shift (yön değişimi)

İlk yarı (0–1800 sn): ana yön 650 araç/saat. İkinci yarı: ana yön 350 araç/saat, yan yollar ilk yarının **3 katı**. Seçim, ikinci yarı ana talebi ve yan çarpanı tarayarak yapıldı (`python3 experiments/scan_shift.py "350,3.0" "300,3.0" "300,3.5" "250,3.5"`, seed 1, zaman kaybı sn):

| Ana (2. yarı) | Yan çarpan | `fixed` | `main_priority` | fark | teleport |
|---|---|---|---|---|---|
| 350 | 3,0 | 46,1 | 70,4 | +53% | 0 |
| 300 | 3,0 | 45,5 | 70,6 | +55% | 0 |
| 300 | 3,5 | 47,0 | 88,8 | +89% | 0 |
| 250 | 3,5 | 46,0 | 88,1 | +91% | 0 |

**350 / ×3,0** seçildi. Sabit `fixed` bu talebi taşıyor (46 sn), teleport yok; ×3,5'lu çiftler ağı gereğinden fazla şişirdiği (3000. saniyede 190–220 araç) için seçilmedi. İlk deneme (350 / ×2,2) çok zayıftı: adaptif, sabit `main_priority`'ye göre yalnızca %3 daha iyiydi.

## 8. Yeniden üretme

    python experiments/run_all.py                                  # normal, surge, lane_drop (3 seed)
    python experiments/run_all.py --scenarios direction_shift      # yön değişimi

Koşu çıktıları `results/raw/` altına yazılır ve `.gitignore`'dadır; özet CSV'ler `results/summary/` altındadır.
