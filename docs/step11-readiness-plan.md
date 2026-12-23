
> Publication copy: historical development context is retained; local audit paths/attachments are omitted. Current PR-tree validation: [publication evidence](publication/step11-validation.json). Operational flight was not tested.

> 22.12.2026 güncel devir: Kullanıcı Step 11 ve Step 12 güvenli yerel geliştirmesini
> birlikte yetkilendirdi. Step 11 yeniden doğrulandı, Step 12 pasif entegrasyonu
> uygulandı. Aşağıdaki önceki geçiş yetkisi sınırlamaları tarihseldir. Güncel sonuçlar
> step11-completion-report.md ve step12-completion-report.md içindedir. Git yayınlama,
> aktif uçuş, donanım ve Step 13 yetkisi yoktur.

# Step 11 — Koşullu Hazırlık ve Uygulama Planı

## Güncel yetki ve inceleme devri — Step 11

Kullanıcının sonraki "Complete Step 11" talimatı tüm güvenli pasif arayüz yazılımını
aynı feature/sensor-data-contracts worktree'sinde yetkilendirdi. Aşağıdaki yalnız
Step 11.1 geçiş sınırları ilk planın tarihsel kaydıdır; Step 12, donanım/aktif uçuş,
Git teslimi ve formal kabul yetkisi verilmedi.

Sensör scalar sözleşmesi, mevcut PositionSnapshot pure adapter'ı, derived result /
processing / immutable provenance ve consumer availability uygulanıp sınandı.
Hedefli 296 geçti; tam 1421 geçti, 1 bilinen Step 9 guard hatası +127 subtest.
Ruff/mypy(60 dosya)/compileall/format temiz. Yeni kaynak/clock/frame semantiği
uydurulmadı; hardware/CV/capture/fusion ve formal kabul açık kalır.
[Güncel tek mimari ve kabul raporu](step11-completion-report.md) /
[güncel kanıt](step11-evidence/completion/results.json) esas alınır.

## İlk Step 11.1 planı — tarihsel kayıt


19.12.2026. **Güncel devir: kullanıcı pasif Step 10 kapsamını kabul etti ve yalnız
Step 11.1 sensör veri sözleşmeleri uygulamasını yetkilendirdi.** Ayrı
feature/sensor-data-contracts dalı yayımlanmış b2dcd1d baseline'ından başlatıldı.
Aşağıdaki plan ilk hazırlık kaydıdır; ilgili geçiş kapısı yalnız Step 11.1 için
açıldı. Step 11.2, üretim adapter'ı, donanım ve uçuş için yetki verilmedi.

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

Step 11.1 kapsamı kullanıcı tarafından yetkilendirildi; daha ileri aşamalar için
kaynak/tüketici gereksinimleri ve ayrı onay beklenir. Step 11 statüsü Space'te değiştirilmedi.

## Step 11.1 uygulama kaydı

Mevcut yerel/uzak Git ağaçları ve Space roadmap/architecture/requirements/ADR/risk
belgeleri okundu. Kamera/sensör/perception üretim kodu bulunmadı; Tuğçe'nin mevcut
navigation ve standalone telemetry bileşenleri korunur. Yalnız immutable scalar
veri sözleşmesi, cached-source Protocol ve saf receipt-age değerlendirmesi uygulanır.
Donanım/ML/sensör modeli veya aktif runtime entegrasyonu yoktur.
[Güncel Step 11.1 raporu](step11-1-sensor-contracts-report.md) uygulama kanıtıdır.
