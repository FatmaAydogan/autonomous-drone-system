# Step 10.5 — Navigation Runtime Safety Compatibility Report

17.12.2026 — İzole feature/navigation-integration dalı. ADR-012 korunur.
Bu çalışma yalnız pasif yazılım kullanılabilirliği sözleşmesidir; uçuş politikası
veya operasyonel görev yürütme onayı değildir.

## İnceleme ve karar

Step 9 supervisor/ownership tasarımı, Step 10.4 snapshot/adaptör sözleşmesi,
MissionCoordinator monitoring_status/tick/stop/acknowledge/cancel/shutdown yolları
ve mevcut testler incelendi. Step 10.4 raporu tek başına runtime'daki müdahale
latch'ini veya daha sonra gelen iptal/shutdown talebini taşıyamıyordu.

MonitoringStatus'a sona eklenen varsayılan False değerli shutdown_requested ve
cancellation_requested alanları aynı mevcut lifecycle kilidi altında üretilir.
İptal alanı stop talebini ve dışarıdan oluşmuş MissionState.CANCELLED durumunu
yansıtır; shutdown öncelikli tanıdır. Eski positional alan sırası korunur.
Yeni lifecycle, güvenlik durumu, event kuyruğu veya onay mekanizması eklenmedi.

## Kullanılabilirlik sözleşmesi

navigation.runtime_availability.navigation_availability(coordinator, max_age_s,
*, expected_system, expected_component) çağrısı canlı monitoring_status okur.
Önbellekteki bir MonitoringStatus veya eski SafetyReport uygulama giriş noktası
olarak alınmaz. Mevcut status erişimi mevcut expiry/overdue tanılarını yenileyebilir;
bu davranış coordinator'a aittir. Tick, telemetry read, start/stop, acknowledge,
recovery veya görev geçişi çağrılmaz.

NavigationAvailability frozen dataclass'tır:
- checked_at: aynı monotonic saat alanında kontrol zamanı.
- monitoring: mevcut immutable MonitoringStatus ve güvenlik tanıları.
- position: yalnız kullanılabilirken özgün immutable PositionSnapshot; aksi halde None.
- valid_until: runtime/yerel yaş sınırlarının en erken üst sınırı; önbellek izni değil.
- reason/detail: türetilmiş tanı; saklanan yeni durum veya transition değildir.
- available: yalnız kullanılabilir konum sonucu; uçuş yetkisi değildir.
- source_age_verified: her zaman False.

| Durum | Sonuç |
|---|---|
| Başlatılmamış/bekleyen monitoring | NOT_STARTED / AWAITING_OBSERVATION, position=None |
| Monitoring durdu | STOPPED, position=None |
| Shutdown | SHUTDOWN, position=None |
| İptal talebi veya CANCELLED görev | CANCELLED, position=None |
| Gözlem devam ediyor | OBSERVATION_IN_PROGRESS, position=None |
| Runtime geçersizliği/gecikme/timeout | Mevcut MonitoringIssue adı ve mevcut tanılar, position=None |
| Eski veya süresi geçmiş navigasyon raporu | EXPIRED, position=None |
| Eksik/tutarsız snapshot veya geçersiz yapılandırma | INVALID, position=None |
| Sağlıklı rapora rağmen bekleyen müdahale | OPERATOR_INTERVENTION, position=None |
| Değerlendirme sırasında yeni monitoring sonucu | MONITORING_CHANGED; yeniden değerlendirme gerekir |
| Geri giden/sonlu olmayan dönüş saati | INVALID_CLOCK veya mevcut coordinator hatası; position=None |
| Güncel, müdahalesiz, tutarlı rapor | available=True, özgün PositionSnapshot |

Connection loss, missing HEARTBEAT ve diğer güvenlik olayları yeni adlarla
kopyalanmaz; MonitoringStatus.pending_safety_events, issue ve last_report üzerinden
görülür. Geçmiş olaylar mevcut coordinator'da saklanır. Sağlıklı gözlem bunları
otomatik temizlemez; yalnız mevcut açık acknowledge sözleşmesi uygulanabilir.
Adaptör kendisi acknowledge çağırmaz ve başarısız recovery/iptal/shutdown çözmez.

Mevcut position_from_report doğrulaması aynen yeniden kullanılır. Süresi geçmiş
veri için yeni NavigationDataExpired, ValueError alt sınıfıdır; mevcut ValueError
handler'ları uyumludur. Gelecek/geçersiz zamanlar ValueError kalır. Tuğçe'nin
public API'leri, source snapshot sözleşmesi ve mevcut assertion'lar değiştirilmedi.

Dönüş öncesinde canlı durum yeniden okunur; araya giren stop/cancel/shutdown veya
yeni rapor aday veriyi geçersiz kılar. Ek okuyucu yoktur. Son saatte runtime'ın
exclusive deadline'ı ve navigasyon adaptörünün inclusive max_age sınırı korunur.
Sonuç bir kontrol anı snapshot'ıdır; atomik uçuş güvenliği veya sonraki anda hâlâ
geçerli olacağı garantisi vermez. Her kullanımdan önce canlı API tekrar çağrılmalıdır.

## Değişiklik listesi

- autonomy/mission_coordinator.py: yalnız MonitoringStatus alanları ve mevcut
  status üretimine iki lifecycle bilgisinin eklenmesi.
- navigation/observation_adapter.py: expiry için ValueError alt sınıfı ve zaman
  hatasının ayırt edilmesi; doğrulama kopyalanmadı.
- navigation/runtime_availability.py: yeni immutable sonuç ve pasif türetme API'si.
- tests/test_navigation_runtime_availability.py: 42 deterministik test.
- README.md, bu rapor, docs/step10-space-update-draft.md: yerel kayıtlar.

DroneController, FlightSupervisor, TelemetryOwnership, PositionSnapshot ve önceki
navigasyon modelleri bu adımda değişmedi. Önceki kullanıcı çalışmaları korunur.

## Son doğrulama

Hedefli navigasyon/telemetri/runtime/lifecycle: 383 geçti, 72 subtest geçti, exit 0.
Tam pytest: 751 geçti, 1 başarısız, 72 subtest geçti, exit 1.
Yeni kullanılabilirlik modülü: 42 test geçti. Bilinen tek başarısızlık:
test_start_mission_succeeds_after_flight_verification; coordinator:1048 mevcut
NotImplementedError. Test atlanmadı/zayıflatılmadı; RUNNING/COMPLETED etkinleştirilmedi.
Ruff navigation/autonomy/telemetry/tests exit 0; mevcut mypy --ignore-missing-imports
--explicit-package-bases aynı kapsamda 40 dosya exit 0; compileall exit 0.
Tracked ve untracked whitespace kontrolleri uygulanır. Cache, JUnit ve ham sonuçlar
eski kanıtların üzerine yazılmadan depo dışındaki geçici dizinde tutulur.

Testler: sağlıklı örnek, nav/runtime expiry, missing position/HEARTBEAT, bağlantı
kaybı, stop, shutdown, coordinator ve manager iptali, pending intervention ve
explicit acknowledgment, aynı/başka thread sahipliği, devam eden/late/timeout
observation, dönüş sırasında lifecycle/rapor değişimi ve saat sınırları.
Test thread'i yalnız scoped ThreadPoolExecutor içinde oluşturulup join edilir;
runtime thread'i yoktur. Fake kaynaklar ve saatler kullanılır; canlı bağlantı yoktur.

## Açık sınırlar ve Step 10 engelleri

Receipt freshness kaynak ölçüm yaşını kanıtlamaz. GPS/EKF kalitesi, replay,
kuyruk gecikmesi, home kimliği/değişimi ve kararlı varış politikası doğrulanmıyor.
Mevcut uzun senkron kontrol fazlarının gözetim boşluğu sürer. Ham transport'u
mekanizma dışında paylaşan kod/süreçler korunmaz. Sonuç kriptografik veya
operasyonel bir authorization nesnesi değildir.

Tek örnek yakınlık görev tamamlanması, iniş veya fiziksel güvenlik değildir.
Fail/terminal görevlerde operasyonel eylem, aktif uçuş iptali, waypoint yürütme
ve otomatik devam davranışları bu sözleşmeyle tanımlanmaz. Yeni fiziksel kurtarma
politikası uygulanmadı. Gerekli operasyonel politikalar ayrıca onaylanmalıdır.

Step 9 resmi tamamlanmadı; bilinen Mission Execution bağımlılığı açık.
Step 10 resmi tamamlanmadı. Sonraki öneri: kaynak zamanı/GPS/home ve stabil varış
kabul kriterlerini ayrı tasarım incelemesinde tanımlamak. Sonraki geliştirme,
SITL/hardware, failsafe tetikleme, Git yazma ve Space uygulaması yapılmadı.
