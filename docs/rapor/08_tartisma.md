## 8. Tartışma

Sonuçlar, Spark göstergelerine dayalı adaptif kontrolün talebin yoğunlaştığı ya da kapasitenin düştüğü durumlarda sabit zamanlı kontrolden belirgin biçimde daha iyi olduğunu gösteriyor. Aynı sonuçlar, kararın hangi veriye ve hangi zaman ölçeğine göre verildiğinin performansı doğrudan etkilediğini de ortaya koyuyor.

### 8.1 Yön değişiminde kazancın kaybolması

direction_shift senaryosunda adaptif kontrol, ham veriyle (`raw`) %12 iyileşme sağlarken Spark göstergeleriyle (`metrics`) sabit plandan farksız kaldı (Tablo 7.4). Verilen karar sayısı da 25'ten 11'e düştü.

Bunun nedeni veri hattının gecikmesi değildir: ölçümden kararın uygulanmasına kadar geçen süre ~3 sn'dir (Tablo 7.6). Asıl neden kararın **zaman ölçeğidir**. `metrics` hâlinde karar servisi 10 saniyelik pencere ortalamalarını görür ve bir plan değişikliği için art arda 3 pencerede yüksek yoğunluk bekler. Yani bir değişikliğe en erken ~30 sn sonra tepki verebilir. Ortalama almak kısa süreli dalgalanmaları da bastırır. Talebin yönü sık değiştiğinde, kontrol daha bir değişikliğe uyum sağlayamadan talep yeniden değişir. `raw` hâlinde ise saniyelik veri görüldüğü için tepki daha hızlıdır.

Bu bir ödünleşimdir: pencereler ve ardışık pencere şartı, planların sürekli gidip gelmesini (flip-flop) önler ve kararları gürültüye karşı kararlı kılar, ama hızlı değişen talebe tepkiyi yavaşlatır. Daha kısa pencereler (ör. 5 sn), kayan (sliding) pencereler ya da talebin yönündeki değişimi ayrıca algılayan bir kural bu senaryoda sonucu iyileştirebilir.

### 8.2 Tek bir sabit planla karşılaştırma

Ana yöne sürekli öncelik veren `main_priority` planı, durağan senaryolarda adaptif kontrolden %10–12 daha iyi sonuç verdi (Tablo 7.3). Bu beklenen bir sonuçtur: talep önceden biliniyorsa en uygun plan baştan uygulanabilir, adaptif kontrol ise önce yoğunluğu algılamak zorundadır. Ancak talebin yönü değiştiğinde aynı plan bekleme süresini %79 artırdı. Adaptif kontrol hiçbir senaryoda sabit zamanlı planın gerisine düşmedi. Bu da adaptif kontrolün asıl değerinin en iyi sonucu vermek değil, **bilinmeyen ya da değişen talebe karşı sağlam olmak** olduğunu gösteriyor. Uygulamada adaptif kontrolün, geçmiş veriye göre seçilmiş bir başlangıç planından başlaması iki yaklaşımın güçlü yanlarını birleştirebilir.

### 8.3 Olay zamanı ve hızlandırılmış simülasyon

Simülasyon deneylerde gerçek saatten 30 kat hızlı çalıştırıldı. Mesajların olay zamanı simülasyon saatine göre ilerlediği için, bir koşu bittiğinde Spark'ın olay zamanı (ve watermark'ı) gerçek saatin çok ilerisinde kalır. Ardından başlayan bir koşunun verileri "geç gelmiş" sayılıp atılır. Bu nedenle her koşudan önce Spark yeniden başlatıldı. Gerçek zamanlı (1×) çalışmada bu sorun oluşmaz. Gerçek bir sistemde ise olay zamanının saat senkronizasyonuna bağlı olduğu ve geç gelen verinin ayrıca ele alınması gerektiği unutulmamalıdır.

### 8.4 Sınırlılıklar

- Sonuçlar simülasyona dayanır. Trafik talebi gerçek sayımlardan değil, senaryo dosyalarındaki sentetik akışlardan üretilmiştir.
- Ağ 3 ışıklı kavşaktan oluşur. Daha büyük ağlarda kavşaklar arası etkileşim farklı sonuçlar doğurabilir.
- Karar servisi önceden tanımlanmış sinyal planları arasında geçiş yapar. Faz sürelerini sürekli olarak optimize etmez.
- Her senaryo × mod için 3 seed koşulmuştur. Standart sapmalar küçük olsa da daha fazla tekrar sonuçların güvenilirliğini artırır.
- Sistem tek bir bilgisayarda (Spark `local[2]`) çalıştırılmıştır. Gerçek bir şehir ölçeğinde Kafka bölümleri ve Spark işçileri yatay olarak ölçeklenmelidir.

### 8.5 Sonuç

Bu projede SUMO simülasyonu, Kafka, Spark Structured Streaming, ClickHouse ve Grafana ile uçtan uca çalışan, tek komutla başlatılabilen bir adaptif trafik sinyal kontrol sistemi geliştirildi. Kararlar Spark'ın ürettiği göstergelerle ayrı bir serviste verildi ve ~3 saniyede kavşağa uygulandı. Adaptif kontrol, durağan yoğun talepte ortalama bekleme süresini %30–39 azalttı ve hiçbir senaryoda sabit zamanlı kontrolün gerisine düşmedi. Yön değişimi senaryosu, pencere boyu ve karar kurallarının talebin değişim hızına göre ayarlanması gerektiğini gösterdi. Bu, sistemin geliştirilmesi için ilk adım olarak öne çıkıyor.