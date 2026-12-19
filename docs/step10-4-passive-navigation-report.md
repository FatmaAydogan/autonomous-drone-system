# Step 10.4 — Passive Navigation Telemetry Integration Report

17.12.2026 — Yalnız izole `feature/navigation-integration` worktree'si.
Step 9 ve Step 10 resmi olarak tamamlanmış değildir. ADR-012 korunur.

## Kapsam ve veri akışı

Mevcut bağlantı → `TelemetryOwnership.claim("observer")` →
`DroneController.observe_flight()` içindeki mevcut tek `recv_match()` çağrısı →
`FlightObservation.position: PositionSnapshot | None` →
`FlightSupervisor` raporu → pasif navigasyon adaptörü → Tuğçe'nin Position ve
tek örnek varış hesabı.

Yeni reader, scheduler, thread, bağlantı veya uçuş komutu yoktur. MissionCoordinator,
FlightSupervisor, TelemetryOwnership ve altı mevcut navigasyon modeli değişmedi.
Sadece gözlem penceresindeki GLOBAL_POSITION_INT doğrulaması genişletildi;
mevcut kontrol/ARM/TAKEOFF/LAND/DISARM yöntemleri değiştirilmedi.

## Sözleşme

PositionSnapshot frozen dataclass'tır. Enlem/boylam derece, relative_altitude_m
metre, system_id/component_id integer ve received_at yerel monotonic zamandır.
message_type sabit GLOBAL_POSITION_INT; source_age_verified False'tur.
FlightObservation da frozen kalır. Yeni opsiyonel alan sona eklendiğinden eski
positional çağrılar ve irtifa alanları korunur; snapshot içermeyen legacy rapor
navigasyonda reddedilir.

Ham lat/lon yalnız boolean olmayan integer kabul eder. Sınırlar kapsayıcı
±900000000 ve ±1800000000; relative_alt signed int32 milimetredir. Float (1.0
dahil), NaN/inf, string, None ve eksik alanlar ölçekleme öncesinde reddedilir.
Kaynak kimlikleri 1..255 integer olmalı ve bağlantının beklenen kaynağına uymalı.
Yabancı mesajlar mevcut sayaçta tutulur; yanlış kaynaktan konum kabul edilmez.
Geçersiz konum önceki snapshot/irtifa/alım zamanını temizler; invalid_messages
raporu sağlıklı kabul etmeyi engeller. Son tarih ve sonrasında gelen örnekler
kabul edilmez; deadline/ownership davranışı korunur.

GLOBAL_POSITION_INT.alt (MSL) kullanılmaz. relative_alt, protokolün home-relative
irtifasıdır; AGL değildir. Waypoint ile aynı home referansının kullanılması gerekir;
home kimliği veya home değişimi şu an doğrulanmıyor. Operasyonel irtifa/geofence
sınırı eklenmedi. Sıfır/negatif ölçülen irtifa desteklenir.

## Adaptör ve uyumluluk

position_from_report(report, max_age_s, *, expected_system, expected_component,
now=None) çağrısı I/O yapmaz. Yalnız RECEIPT_HEALTHY olayını ve açıkça False
müdahale bayrağını kabul eder; eksik snapshot/heartbeat, geçersiz veri, kaynak
uyuşmazlığı, tutarsız irtifa/zaman, gelecekteki veya süresi geçmiş zamanlar reddedilir.
Report, heartbeat ve konum alım yaşları ayrı ayrı sınanır; tam yaş sınırı kabul edilir.
Başarısızlıklar ValueError üretir; yanlış snapshot nesne türü TypeError üretir.
now yalnız aynı monotonic saat alanından verilmelidir; varsayılan time.monotonic'tir.

Adaptör Tuğçe'nin Position constructor'ını kullanır, constructor'ın atadığı geçici
zamanı dışarıya vermeden önce snapshot'ın özgün received_at değeriyle değiştirir.
Her çağrı bağımsız Position üretir; legacy nesne değiştirilebilir olsa da immutable
snapshot değişmez. Constructor veya mevcut API değiştirilmedi.

has_reached_waypoint_from_report aynı kontrollerden sonra mevcut
has_reached_waypoint hesabını bir kez çağırır. Sleep/döngü/komut/state değişimi yoktur.
Bu adaptör runtime scheduler'a veya MissionCoordinator'a otomatik bağlanmadı.
Runtime kullanan çağıran, monitoring_status.receipt_current ve müdahale kayıtlarını
ayrıca denetlemelidir. Önbellekteki rapor iptal/shutdown otoritesi taşımaz; geçerli
geometrik veri görevi sürdürme veya bir olayı onaylama yetkisi değildir.

## Dosyalar

Değişti: autonomy/drone_controller.py, telemetry/flight_observation.py,
tests/test_flight_supervisor.py, README.md. Observer testlerindeki geçerli mesajlar
lat/lon=0 alanlarıyla tamamlandı; eski assertion'lar korunur.
Yeni: navigation/observation_adapter.py, tests/test_passive_navigation.py,
bu rapor ve docs/step10-space-update-draft.md.
Önceki 13 saf navigasyon kaynak/test dosyasının Step 10.3 içerikleri korunur.

## Doğrulama

109 yeni pasif entegrasyon testi. Hedefli navigasyon/observer/ownership/runtime/
lifecycle koşusu: 341 geçti, 72 subtest geçti, exit 0.
Tam regresyon: 709 geçti, 1 başarısız, 72 subtest geçti, exit 1.
Bilinen hata test_start_mission_succeeds_after_flight_verification;
MissionCoordinator:1043 NotImplementedError koruması; RUNNING etkinleştirilmedi.
Ruff navigation/autonomy/telemetry/tests exit 0; mypy --ignore-missing-imports
--explicit-package-bases aynı kapsamda 38 dosya exit 0; compileall exit 0.
git diff --check ve yeni dosyaların ayrı whitespace kontrolleri çalıştırılır.
Mypy üçüncü tarafların tam tip doğrulaması değildir. Geçici log/manifest/JUnit
çıktıları mevcut tarihsel Step 9 kanıtlarını değiştirmeden depo dışında tutulur.

## Sınırlar ve kalan işler

Kaynak time_boot_ms/ölçüm yaşı, GPS fix/EKF kalitesi, replay/kuyruk gecikmesi,
pose doğruluğu, home değişimi ve stabil varış süresi doğrulanmıyor. Sağlıklı alım
raporu fiziksel güvenlik değildir. Kaynak kimliği kontrolü kriptografik kimlik
veya MAVLink signing doğrulaması değildir. Snapshot'lar taşıma katmanından alınan
veriyi temsil eder; elle oluşturulan nesneler yetkilendirme kanıtı değildir.

Timeout kooperatiftir; bloke olmuş transport'u zorla kesmez. Uzun kontrol
fazlarında kesintisiz gözetim garantisi yoktur. İptal/shutdown önceki veriyi geriye
dönük değiştirmez. Sonraki değerlendirmeler için çağıranın yaşam döngüsü ve tazelik
sözleşmesi gereklidir. Tek örnek yakınlık başarıyla iniş veya görev tamamlanması
değildir. Müdahale kayıtları temizlenmez ve görev otomatik devam etmez.

Sıradaki öneri: pasif tüketici için lifecycle/runtime kullanılabilirlik sözleşmesi
ve kaynak zaman/GPS/home kalite gereksinimlerinin ayrı tasarım incelemesi.
Sonraki geliştirme aşaması, SITL, donanım ve uçuş davranışı başlatılmadı.
Git stage/commit/push yapılmadı; Space güncellenmedi.
