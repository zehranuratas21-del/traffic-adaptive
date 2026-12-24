# Gerçek Zamanlı Büyük Veri Tabanlı Adaptif Trafik Sinyal Kontrol Sistemi

**Yazılım Geliştirme Laboratuvarı-I — Proje 2 Raporu**
Kocaeli Üniversitesi, 2026–2027 Güz

## Özet

Sabit zamanlı trafik sinyalleri, gün içinde değişen ya da beklenmedik biçimde artan trafiğe uyum sağlayamaz. Bu projede, İzmit'te Gazi Mustafa Kemal Bulvarı üzerindeki birbirine bağlı üç ışıklı kavşak için gerçek zamanlı ve büyük veri tabanlı bir adaptif sinyal kontrol sistemi geliştirilmiştir. Kavşaklar OpenStreetMap verisinden SUMO'da modellenmiş, simülasyon ölçümleri Apache Kafka üzerinden Apache Spark Structured Streaming'e aktarılmıştır. Spark'ın 10 saniyelik pencerelerde hesapladığı göstergeleri ayrı bir karar servisi okuyarak eşik kurallarıyla sinyal planını değiştirmiş, kararlar Kafka üzerinden SUMO'ya geri gönderilmiştir. Bütün veriler ClickHouse'ta saklanmış ve Grafana ile canlı izlenmiştir. Sistem tek bir Docker Compose komutuyla başlatılabilmektedir.

Dört senaryoda (normal, ani talep artışı, şerit kapanması, yön değişimi) sabit zamanlı, ana yöne öncelikli sabit ve adaptif kontrol üçer seed ile karşılaştırılmıştır (toplam 36 koşu). Adaptif kontrol, ortalama bekleme süresini sabit zamanlı kontrole göre normal senaryoda %30,3, ani talep artışında %32,0 ve şerit kapanmasında %39,4 azaltmıştır. Yön değişimi senaryosunda anlamlı bir fark oluşmamıştır. Veri hattı hiç mesaj kaybetmemiş, bir ölçümden kararın kavşağa uygulanmasına kadar geçen süre yaklaşık 3 saniye olmuştur.

**Anahtar kelimeler:** adaptif trafik sinyal kontrolü, akış işleme, Apache Kafka, Apache Spark, SUMO, gerçek zamanlı sistemler

## İçindekiler

1. Problem Tanımı
2. Seçilen Gerçek Konum
3. Veri ve Senaryo Hazırlama
4. Yazılım Mimarisi
5. Eşik (Threshold) Mantığı
6. Deneysel Tasarım
7. Sonuçlar
8. Tartışma
9. Kaynaklar