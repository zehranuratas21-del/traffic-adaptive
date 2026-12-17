# Seçilen konum

Bölge: İzmit (Kocaeli), Gazi Mustafa Kemal Bulvarı boyunca doğu-batı hattı.
Veri kaynağı: OpenStreetMap (© OpenStreetMap contributors), Overpass Turbo ile dışa aktarım.

## Gerekçe
- Aynı ana cadde üzerinde art arda 3 gerçek ışıklı kavşak seçildi (J1, J2, J3).
- Kavşaklar arası mesafeler: J1-J2 200 m, J2-J3 433 m (planın 200-600 m şartına uygun).
- Üçü de sade 4 kollu kavşak; ayrık yollu karmaşık kavşaklar bilerek dışarıda bırakıldı.
- Ağ OSM'den netconvert ile üretildi, komutlar sumo/network/build_network.sh içinde.

## Notlar
- Önce D100 civarındaki karmaşık kavşaklar denendi, çok kollu ve ayrık yollu olduğu için elendi.
- Alanda 5 ışık grubu üretildi; 2 tanesi tek bağlantılı yaya ışığı olduğu için elendi.
