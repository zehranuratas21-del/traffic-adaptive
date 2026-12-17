# Seçilen konum

Bölge: İzmit (Kocaeli), Gazi Mustafa Kemal Bulvarı boyunca doğu-batı hattı.
Veri kaynağı: OpenStreetMap (© OpenStreetMap contributors), Overpass Turbo ile dışa aktarım.

## Gerekçe
- Aynı ana cadde üzerinde art arda 4 ışıklı kavşak var, birbirini etkiliyorlar.
- Kavşaklar arası mesafeler: 200 m, 433 m, 342 m (planın 200-600 m şartına uygun).
- Kavşaklar sade 4 kollu yapıda; ayrık yollu karmaşık kavşaklar bilerek dışarıda bırakıldı.
- Ağ OSM'den netconvert ile üretildi, komutlar sumo/network/build_network.sh içinde.

## Notlar
- Önce D100 civarındaki karmaşık kavşaklar denendi, çok kollu ve ayrık yollu olduğu için elendi.
- Alanda 5 ışıklı kavşak üretildi; bulvar dışında kalan 1 tanesi kullanılmayacak.
