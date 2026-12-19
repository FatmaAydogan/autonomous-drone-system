# Autonomous Drone System

ArduPilot, MAVLink ve Python tabanlı görev yönetimi projesi. Step 9 tamamlanmadı;
görev yürütme koruması aktiftir. İzole `feature/navigation-integration` dalında
Step 10 pasif navigasyon yazılımı kabul incelemesine hazırdır. Operasyonel uçuş
ve gerçek donanım kullanımı bu çalışmanın kapsamında değildir.

Güvenli otomatik kontroller için mevcut Conda ortamı:

```bash
conda activate ardupilot-dev
python -m pytest tests/ -q
python -m ruff check autonomy/ tests/
git diff --check
```

`tests/conftest.py` otomatik testlerde canlı `mavlink_connection` açılmasını
engeller. Bağlantı fabrikasını inceleyen testler ayrıca mock kullanır. Bu koruma
üretim kodunu veya elle çalıştırılan betikleri değiştirmez.

`test_start_mission_succeeds_after_flight_verification`, eksik görev yürütme
yaşam döngüsü nedeniyle hâlâ başarısızdır; hata atlanmaz veya gizlenmez.
Diğer testlerin geçmesi uçuş güvenliği kanıtı değildir.

`autonomy/drone_controller.py` dosyasını doğrudan çalıştırmak uçuş denemesi
başlatabilir. Bu inceleme kapsamında çalıştırılmadı. SITL uçuşları ve failsafe
senaryoları ayrı, açık yetkilendirme gerektirir.

- [Step 9 inceleme ve devir raporu](docs/step9-review.md)
- [İlk güvenlik gözetimi ve yaşam döngüsü raporu](docs/step9-supervision-report.md)
- [Step 9.157 periyodik gözlem tamamlama raporu](docs/step9-runtime-supervision-report.md)
- [Gözlem ve sahiplik tasarımı](docs/step9-supervision-design.md)
- [Yetkilendirme bekleyen SITL doğrulama planı](docs/step9-sitl-validation-plan.md)
- [Space güncelleme taslağı](docs/step9-space-update-draft.md)
- [Otomatik kontrol kanıtları](docs/step9-evidence/results.json)
- [Sorumluluk dağılımı](CONTRIBUTING.md)

`FlightSupervisor` çağıran tarafından çalıştırılan, yalnız gözlem/raporlama
bileşenidir. `DroneController.observe_flight()` uçuş komutu veya mesaj akışı
isteği göndermez. Kontrol işlemleri ve observer aynı controller'da tek telemetri
sahipliği kullanır; ham bağlantıyı doğrudan başka okuyucuyla paylaşmak bu
korumanın kapsamı dışındadır. Arka plan scheduler veya subscriber eklenmedi.

`MissionCoordinator.cancel_mission()` ARM denemesi öncesinde yalnız mantıksal
iptal yapabilir. ARM/TAKEOFF sonrasında açık operatör müdahalesi hatası verir;
güvenli iniş veya otomatik DISARM varsaymaz. Stop talepleri kontrol noktalarında
uygulanır; sürmekte olan komut anında kesilmez. `shutdown()` yerel gözlemi
durdurur ve yeni başlangıcı engeller; uçuşu sonlandırmaz veya transport'u
kapatmaz. Onaylı aktif uçuş politikası ve SITL kanıtı hâlâ gereklidir.

Step 9.157 ile Coordinator'a `start_monitoring(config)`, `monitoring_tick()` ve
`stop_monitoring()` eklendi. Tick uygulamanın kendi döngüsünden çağrılır;
zamanlayıcı thread veya otomatik MissionState.RUNNING geçişi yoktur. Süreler
MonitoringConfig ile açıkça verilir. Uzun kontrol fazları gözetimi geciktirebilir.

`monitoring_status.receipt_current` yalnız yerel alım kullanılabilirliğidir.
Hatalar sonradan olumlu veri gelse de müdahale kaydında kalır. Tanı onayı için
`acknowledge_monitoring(incident_id, note)` en son olay kimliğini, güncel olumlu
gözlemi ve açıklamayı ister. İptal/shutdown veya başarısız kurtarmayı temizlemez;
görevi sürdürmez ve uçuş yetkisi vermez. Ayrıntılı sözleşme rapordadır.

17.12.2026 son otomatik sonuç: **554 geçti, 1 başarısız, 0 atlandı**. Ayrıntılar
ve kaynak hash'leri [runtime kanıtlarında](docs/step9-evidence/runtime-supervision/results.json).
Önceki 463/1 sonucu [önceki gözetim kanıtlarında](docs/step9-evidence/supervision/results.json)
korunur. Bu sonuçlar SITL uçuş doğrulaması değildir.

## Step 10.4 — Pasif navigasyon entegrasyonu

`DroneController.observe_flight()` mevcut TelemetryOwnership altında tek okuma
penceresinde ham lat/lon/relative_alt alanlarını doğrular ve değişmez
`PositionSnapshot` üretir. `FlightObservation.position` opsiyonel ek alandır;
eski positional constructor çağrıları korunur. Konumu olmayan legacy gözlem,
navigasyon adaptörüne veri sağlayamaz.

`navigation.observation_adapter.position_from_report()` başarılı rapordaki
kaynak kimliği ve yerel alım yaşını yeniden doğrular. Tuğçe'nin Position nesnesine
özgün alım zamanı aktarılır; yeni kaynak zamanı üretilmez.
`has_reached_waypoint_from_report()` yalnız tek örneğin yakınlığını değerlendirir.
İkinci okuyucu, background thread, uçuş komutu veya görev geçişi yoktur.

Son kontrol: **709 geçti, 1 bilinen başarısız, 72 subtest geçti**; hedefli koşu
341 geçti. Ruff, sınırlı mypy ve compileall temiz. Bu sonuçlar uçuş güvenliği,
GPS kalitesi veya kaynak ölçüm güncelliği kanıtı değildir.

- [Step 10.4 entegrasyon sözleşmesi ve sonuçlar](docs/step10-4-passive-navigation-report.md)
- [Uygulanmamış konsolide Space taslağı](docs/step10-space-update-draft.md)

Çağıran uygulama, güncel runtime durumunu ve operatör müdahalesi kayıtlarını
ayrıca dikkate almalıdır. Önbellekteki bir rapor iptal/shutdown durumunu kendi
başına taşımaz; yakınlık sonucu görev devamı, tamamlanması veya iniş kanıtı değildir.

## Step 10.5 — Runtime navigasyon kullanılabilirliği

`navigation.runtime_availability.navigation_availability(coordinator, max_age_s,
expected_system=..., expected_component=...)` canlı monitoring durumundan değişmez
bir sonuç türetir. Okuma/tick başlatmaz ve görev/araç komutu göndermez. Kullanılabilir
sonuç yalnız kontrol anında geçerlidir; `valid_until` bir önbellek kullanım izni değildir.
Her kullanım öncesinde yeniden değerlendirin.

Monitoring durduğunda, iptal/shutdown sonrasında veya müdahale beklenirken sonuç
konum içermez. Sağlıklı yeni rapor eski müdahale gereksinimini atlayamaz. Mevcut
coordinator onay sözleşmesi dışında olay temizleme veya otomatik görev devamı yoktur.
Eski `position_from_report`/varış yardımcıları düşük seviyeli geometrik API'lerdir;
runtime kullanılabilirlik veya operasyonel kontrol yetkisi sağlamazlar.

Son kontrol: **751 geçti, 1 bilinen başarısız; 72 subtest geçti**. Hedefli koşu:
383 geçti. Ruff, sınırlı mypy ve compileall temiz. 42 yeni kullanılabilirlik testi.
[Step 10.5 sözleşmesi, sonuçlar ve açık sınırlar](docs/step10-5-runtime-compatibility-report.md).
Step 9 tamamlanmadı; Step 10 resmen tamamlandı olarak işaretlenmedi.

## Step 10.8 — Sayısal taşma düzeltmesi

19.12.2026 — `numeric_validation.is_finite_number()` yalnız sayısal sonluluk
kontrolündeki OverflowError'ı geçersiz değer olarak ele alır. Waypoint/Position
irtifası, varış toleransları, yaş sınırları ve snapshot/rapor zamanları mevcut
exception sözleşmeleriyle reddedilir. Girdiler kırpılmaz veya dönüştürülmez.
Runtime yaş parametresinde taşma yerine INVALID ve position=None döner.

221 yeni regresyon testi geçti. Hedefli koşu **604 geçti**, tam regresyon
**972 geçti, 1 bilinen başarısız; 72 subtest geçti**. Ruff, sınırlı mypy ve
compileall temiz. Rota mutasyonu ve uçuş politikası bu adımda değiştirilmedi.
[Ayrıntılı Step 10.8 düzeltme raporu](docs/step10-8-numeric-overflow-report.md).

## Step 10 — Güncel kabul incelemesi (19.12.2026)

Waypoint değerleri constructor ve tüketim noktalarında aynı kurallarla doğrulanır.
Route ekleme/okuma ve arrival, sonradan bozulmuş hedefi reddeder; identity ve sıra
korunur. Eski tuple'daki hedef de arrival öncesi doğrulanır. Concurrent mutation
atomikliği sağlanmaz. Legacy Position'ın bozuk alım zamanı güncel sayılmaz.

Son doğrulama: **1044 geçti, 1 bilinen Step 9 hatası; 72 subtest geçti**.
Hedefli koşu 676 geçti. Ruff, mevcut mypy (43 dosya), compileall, hedefli format
ve whitespace temiz. Coverage/Bandit kurulu/yapılandırılmış olmadığından ölçülmedi.
Yeni uçuş komutu, reader, thread veya görev geçişi eklenmedi.

- [Development Completion Report ve kabul kontrol listesi](docs/step10-completion-report.md)
- [Teknik mimari ve veri sözleşmeleri](docs/step10-architecture.md)
- [NAV10 kabul/test matrisi](docs/step10-requirements-traceability.md)
- [Güncel doğrulama kanıtı](docs/step10-evidence/completion/results.json)
- [Koşullu Step 11 hazırlık planı](docs/step11-readiness-plan.md)

Yukarıdaki önceki bölüm sonuçları ilgili tarihsel koşulara aittir. Resmî Step 10
tamamlanması ve Step 11 geçişi kullanıcı onayı bekler. Step 9 açık kalır.

## Step 10.9 — Main uzlaştırması (yerel)

Güncel main ayrı `feature/navigation-main-reconciliation` dalında uzlaştırıldı.
Tuğçe'nin standalone decoder/reader/arrival-monitor bileşenleri korunur; shared
runtime transport'una bağlanmaz. 58 yeni regresyon vakası eklendi. Tam koşu
1125 geçti, 1 bilinen Step 9 hatası; 127 subtest geçti. Hedefli 757 geçti.
Ruff, mevcut mypy (50 dosya), compileall temiz. Main/PR güncellenmedi ve push yok.
[Ayrıntılı uzlaştırma raporu](docs/step10-9-main-reconciliation-report.md).
