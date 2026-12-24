## 6. Deneysel Tasarım

Deneylerin amacı, önerilen eşik tabanlı adaptif kontrolün sabit zamanlı kontrole göre trafik performansını ve sistem gecikmesini nasıl etkilediğini ölçmektir.

### 6.1 Karşılaştırılan yöntemler

| Yöntem | Açıklama |
|---|---|
| Sabit zamanlı (`fixed`) | Sabit planla çalışan taban çizgisi |
| Adaptif (`adaptive`) | Karar servisi planı eşiklere göre değiştirir (bölüm 5) |
| Sabit `main_priority` | Ana yöne sürekli öncelik veren tek bir sabit plan. Adaptifliğin kazancının yalnızca "ana yöne daha çok yeşil" vermekten gelip gelmediğini ayırt etmek için ek taban |

### 6.2 Adil karşılaştırma koşulları

- **Aynı ağ ve aynı talep:** Üç yöntem de aynı SUMO ağında ve aynı rota dosyasıyla koşar. Aynı tohum her zaman aynı rota dosyasını üretir.
- **Aynı süre ve başlangıç:** Her koşu 3600 sn sürer ve boş ağla başlar.
- **Tekrar:** Her senaryo 3 farklı tohumla (1, 2, 3) koşulur. Sonuçlar tohumlar üzerinden ortalama ± standart sapma olarak raporlanır.
- **Tekrarlanabilirlik:** Temiz bir klonda aynı tohumla `normal`/`fixed` koşusu, özgün koşuyla birebir aynı sonuçları verdi (2243 araç, ortalama seyahat süresi 116,14 sn, bekleme 32,03 sn).

### 6.3 Koşu sayısı

4 senaryo × 3 tohum × (sabit, adaptif, sabit `main_priority`) = 36 koşu. Adaptif koşular ayrıca ikinci karar girdisiyle tekrarlanmıştır (12 koşu). İki karar girdisi:

- `metrics`: karar servisi Spark'ın 10 sn'lik pencere göstergelerini kullanır. Projenin asıl tasarımı budur ve ana sonuçlar bu hâlle verilir.
- `raw`: karar servisi pencereyi doğrudan `traffic.raw`'dan hesaplar, Spark'ın gecikmesi olmadan. Karşılaştırma için kullanılır (bölüm 7.4).

### 6.4 Ölçülen metrikler

| Boyut | Metrik | Kaynak |
|---|---|---|
| Trafik | Ortalama bekleme süresi, seyahat süresi, zaman kaybı, duruş sayısı, ortalama hız, throughput | SUMO `tripinfo.xml` (araç başına) |
| Sistem | Uçtan uca gecikme ve aşamaları, işlenen kayıt/sn, mesaj kaybı | `signal.applied` ve `stream_progress` zaman damgaları, ClickHouse |
| Karşılaştırma | Sabit zamanlıya göre yüzde iyileşme | Tohum ortalamaları üzerinden |

Gecikme yalnızca duvar saati damgalarının farkıyla hesaplanır (bölüm 4.3). Kontrol değişiklikleri Grafana'da plan zaman çizelgesiyle izlenir.

### 6.5 Deneyin işletilmesi

Koşular `experiments/run_all.py` ile Docker içinde çalıştırılır. Simülasyon, hızlandırma faktörü 30 ile koşturulur (bir koşu yaklaşık 2 dakika). `metrics` hâlinde bir koşu bitince Spark'ın olay-zamanı watermark'ı simülasyonun bir saatlik olay zamanının sonuna ilerler. Sonraki koşunun kayıtları "geç veri" sayılıp atılacağı için **her adaptif `metrics` koşusundan önce Spark kapsayıcısı yeniden oluşturulur** (`experiments/run_adaptive_metrics.py`). Bu önlem alınmadığında ilk koşudan sonraki koşularda karar üretilmemiştir.

Komutlar ve seçenekler `docs/simulation.md` dosyasında, sonuçlar bölüm 7'dedir.
