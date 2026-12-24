## 1. Problem Tanımı

### 1.1 Motivasyon

Kentsel kavşaklarda trafik sinyalleri çoğunlukla sabit zamanlı planlarla çalışır. Sabit plan, ortalama bir talep için hazırlanır ve gün içinde veya bölgesel olarak değişen trafiğe doğrudan uyum sağlayamaz. Ani talep artışı, yan yoldan yoğun katılım ya da bir şeridin kapanması gibi durumlarda bir yönde kuyruk büyürken diğer yönde yeşil süre boşa geçebilir.

### 1.2 Problem

Ele alınan problem, bağlantılı kavşaklardan sürekli üretilen akış verisinin yakın gerçek zamanlı olarak analiz edilmesi ve yoğunluk belirli eşikleri aştığında uygun sinyal planının otomatik seçilmesidir. Bunun için gerekli olan şeyler şunlardır:

- Kavşaklardan gelen ölçümlerin kesintisiz bir veri akışı olarak alınması,
- Akışın kısa zaman pencerelerinde kavşak düzeyinde göstergelere (kuyruk, bekleme, hız, doluluk) dönüştürülmesi,
- Göstergelere dayalı bir karar mekanizmasının planı seçmesi ve simülasyona geri uygulaması,
- Bütün bu zincirin gecikmesinin ölçülmesi.

Zorluk yalnızca karar vermek değildir. Kararın kararsızlık yaratmadan (plan sürekli değişmeden) ve makul bir gecikmeyle verilmesi gerekir.

### 1.3 Amaç

Bu çalışmanın amacı, makine öğrenmesi veya pekiştirmeli öğrenme kullanmadan, ölçülebilir trafik göstergelerine dayalı bir **eşik tabanlı kontrol mekanizması** geliştirmek ve bu mekanizmanın sabit zamanlı kontrolle karşılaştırıldığında trafik performansına ve sistem gecikmesine etkisini deneysel olarak değerlendirmektir.

İkincil bir amaç, SUMO, Apache Kafka, Apache Spark, ClickHouse, Grafana ve Docker'ı tek bir bütünleşik, tekrarlanabilir mimaride birlikte kullanarak büyük veri akışının alınmasından karar üretimine ve kararın simülasyona geri beslenmesine kadar uzanan zinciri uygulamalı olarak göstermektir.

### 1.4 Kapsam ve yaklaşım

- Çalışma, gerçek bir kentsel koridordaki (İzmit, Gazi Mustafa Kemal Bulvarı) üç ardışık sinyalize kavşakta yürütülmüştür (bölüm 2).
- Trafik talebi sentetik ve tekrarlanabilir biçimde üretilmiştir. Normal bir senaryo, iki yoğunluk/bozulma senaryosu ve bir ek yön değişimi senaryosu tanımlanmıştır (bölüm 3).
- Sistem servis tabanlıdır. Analiz (Spark) ve kontrol (karar servisi) katmanları ayrı tutulmuş, bütün servisler Docker Compose ile başlatılır (bölüm 4).
- Karar mantığı yoğunluk seviyeleri, ardışık pencere, histerezis ve asgari kontrol aralığına dayanır (bölüm 5).
- Karşılaştırma, aynı ağ ve aynı talep altında sabit zamanlı ve adaptif kontrol arasında, her senaryo için üç farklı rastgele tohumla yapılmıştır (bölüm 6).

### 1.5 Raporun yapısı

Bölüm 2 seçilen konumu, bölüm 3 veri ve senaryo hazırlama sürecini, bölüm 4 yazılım mimarisini, bölüm 5 eşik mantığını ve bölüm 6 deneysel tasarımı anlatır. Sonuçlar bölüm 7'de verilir, bölüm 8'de tartışılır.
