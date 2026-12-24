## 2. Seçilen Gerçek Konum

Çalışma, Kocaeli'nin İzmit ilçesinde, **Gazi Mustafa Kemal Bulvarı** üzerindeki üç ardışık sinyalize kavşakta (J1, J2, J3) yürütülmüştür. Kavşaklar aynı koridor üzerinde art arda sıralandığı için birinin kuyruğu ve yeşil süresi diğerinin akışını doğrudan etkiler. Bu durum, proje tanımındaki "trafik akışı açısından birbirini etkileyen en az üç bağlantılı sinyalize kavşak" koşulunu karşılar.

| Özellik | Değer |
|---|---|
| Konum | İzmit, Gazi Mustafa Kemal Bulvarı |
| Kavşak sayısı | 3 sinyalize kavşak (J1, J2, J3) |
| J1 – J2 mesafesi | 200 m |
| J2 – J3 mesafesi | 433 m |
| Ana yol | Her iki yönde 2 şerit |
| Yan yollar | Her kavşakta yan yaklaşımlar |
| Ölçüm noktaları | Her yaklaşımda E2 (şerit alanı) detektörü |

J1 ile J2 arasındaki 200 m'lik kısa mesafe, J1'de oluşan bir kuyruğun J2'ye kadar geri yayılabilmesine yol açtığı için kavşakların birlikte ele alınmasını gerektirir. J2–J3 arası daha uzundur ve kuyruğun yayılması için daha fazla yer bırakır.

Yol geometrisi ve kavşak bağlantıları OpenStreetMap'ten alınmış ve SUMO'nun `netconvert` aracıyla SUMO ağına dönüştürülmüştür. Kavşaklardaki sinyal planları ve detektör yerleşimi bu ağın üzerine ayrıca tanımlanmıştır (bkz. bölüm 3). Harita verisi © OpenStreetMap katkıcıları, ODbL lisanslıdır.

![Çalışma bölgesi: Gazi Mustafa Kemal Bulvarı, İzmit (© OpenStreetMap katkıcıları)](docs/rapor/img/harita.png)

Gerçek trafik sayım verisi kullanılmamıştır. Proje tanımı bunu zorunlu tutmaz ve talep, kontrollü ve tekrarlanabilir olması için sentetik olarak üretilmiştir (bölüm 3).
