# Step 11 — Koşullu Hazırlık ve Uygulama Planı

19.12.2026. **Üretim kodu uygulanmadı; aşama geçişi yapılmadı.**

## Doğrulanmış yol haritası

[01 — Development Roadmap](https://chatgpt.com/space/page_b6cd96cde2a48191a9f4a64d4d212728)
içindeki tam başlık **"Perception ve sensör verisi arayüzleri"**.
Aşama 3 — İleri seviye geliştirme ve doğrulama altında yer alıyor.
Beklenen çıktı "Sensör arayüzü inceleme kaydı". Bağımlılıklar "İnceleme sırasında
kaydedilecek"; tamamlanma kriteri mevcut genel kayıt/kanıt/güvenlik incelemesi
kuralıdır. Kamera/sensör türü, algoritma, veri hızı, doğruluk veya özel kabul
eşikleri henüz tanımlanmamış. Bunlar yol haritasında varmış gibi varsayılmaz.

Requirements sayfasında Perception and Sensors kategorisi Doğrulanmadı;
ayrıntılı onaylı gereksinim kaydı yok. Architecture sayfası onaylı perception
arayüzü tanımlamıyor. CONTRIBUTING görev dağılımında Tuğçe perception/sensör
mantığını; ortak çalışma entegrasyon/test/güvenlik kararlarını kapsıyor.

## Bağımlılıklar ve geçiş kapısı

1. Kullanıcı Step 10 Completion Report'u ve pasif kapsam sınırlamalarını inceler.
2. Step 10 kabulü ve Step 11 başlangıcı için açık geçiş onayı alınır.
3. Step 9 Mission Execution, aktif iptal/recovery ve SITL güvenlik açıkları
   taşınır; sensör arayüz çalışması bunları kapatmış sayılmaz.
4. Step 10 immutable receipt/source sözleşmesi ve tek transport sahipliği örnek
   olarak kullanılabilir; perception tüketicisi ikinci MAVLink okuyucusu açmamalı.
5. Sensör sonucunun fiziksel uçuş otoritesi olmayacağı sınırı korunur.

Bu plan, donanım veya yeni runtime bağımlılığı kurma yetkisi değildir.

## Önerilen uygulama sırası — onay sonrası

| Sıra | Öneri | Deterministik non-flight kanıt |
|---|---|---|
| 1 | Mevcut sensor/perception kodu ve Tuğçe'nin güncel dallarını envanterle; kaynak/tüketici ihtiyacını belirle | Salt okunur envanter ve gereksinim–arayüz matrisi |
| 2 | Tek küçük sensör gözlemi sözleşmesini ilgili kişiyle tanımla | Sentetik valid/missing/invalid/stale/source mismatch örnekleri |
| 3 | Kaynak/receipt zaman alanlarını ve unavailable/error davranışını netleştir | Fake clock, gecikme ve değişmezlik testleri |
| 4 | Protokol/dependency injection ile fake kaynak adaptörünü değerlendir | Tek tüketici, lifecycle ve exception testleri |
| 5 | Üretim sensör adapter'ını yalnız onaylı kapsamda uygula | Donanımsız fixture verileri ve pasif entegrasyon |

Bu öneriler yeni onaylanmış sensör veya algoritma gereksinimleri değildir.
Gerçek veri ihtiyacı belirlenmeden OpenCV/ML modeli, kamera driver'ı, yeni
thread/queue veya görüntü işleme hattı eklenmemelidir.

## Ayrı yetkilendirme gerektiren işlemler

- Gerçek kamera/sensör veya donanım bağlantısı ve veri erişimi.
- MAVLink transport paylaşımı, canlı SITL/hardware bağlantısı ve worker yaşam döngüsü.
- Sensör sonucunu uçuş komutuna, hassas inişe veya otomatik görev kararına bağlama.
- Operasyonel GPS/EKF/algılama güvenilirliği eşikleri ve hata durumunda fiziksel eylem.
- Git commit/push/PR ve Space durum değişiklikleri.

## İlk önerilen geliştirme görevi

**Step 10 kabulü ve ayrı Step 11 geçiş onayı sonrasında:** seçilecek sensör
kaynağı/tüketicisi için veri sözleşmesini ve sentetik test örneklerini hazırlamak.
Önce bilinmeyen gereksinimler kaydedilir; canlı sensör veya otonom kontrol başlatılmaz.

Step 11'e hazır olma değerlendirmesi: planlama hazır; ayrıntılı kapsam/kabul ve
kullanıcı geçiş onayı bekleniyor. Step 11 statüsü Space'te değiştirilmedi.
