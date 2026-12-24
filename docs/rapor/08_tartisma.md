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