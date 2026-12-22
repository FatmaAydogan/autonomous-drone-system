# Step 9 — Proposed Safety Policy Register

> Publication copy: historical development context is retained; local audit paths/attachments are omitted. Current PR-tree validation: [publication evidence](publication/step9-validation.json). Operational flight was not tested.


22.12.2026. Bu yerel kayıt yeni ADR veya operasyonel onay değildir. ADR-012'nin
Accepted sorumluluk sınırları korunur. Aşağıdaki gelecekteki eylemler **Proposed /
approval required** durumundadır; hiçbir eşik, RTL/LAND/DISARM seçimi uygulanmadı.

| Yerel referans | Mevcut uygulama / kabul edilmiş sınır | Gelecek karar ve eksik kanıt |
|---|---|---|
| S9-POL-01 | Preparation mevcut API'de kalır; unsupported start uçuş öncesi reddedilir, READY korunur | Active start authorization/inhibit, GPS/EKF/ownership kanıtı, politika sorumlusu ve acceptance criteria onay bekler |
| S9-POL-02 | Saf route/arrival proximity araçları var; waypoint advancement ve completion yok | Command authority, route identity/version, home/frame, tolerance, stable dwell, deadlines, retry ve mission end-state Fatma/Tuğçe ortak incelemesi ve onay bekler |
| S9-POL-03 | Supervisor bağlantı/timeout/stale/invalid telemetry gibi gözlem sorunlarını raporlar; uçuş komutu seçmez | Aşağıdaki fault-specific fiziksel davranış, eşikler ve kanıtlar onay bekler |
| S9-POL-04 | ADR-012: mantıksal iptal iniş kanıtı değildir; ARM/aktif uçuş/recovery sonrası cancel/shutdown operator intervention gerektirir; transport otomatik kapanmaz | Aktif execution sonlandırma, operatör takeover, yeniden giriş ve shutdown sırasında sorumluluk devri onay bekler |
| S9-POL-05 | Mevcut recovery aynı anda ikinci girişe izin vermez; supervisor yeni recovery seçmez; LAND/RTL/SMART_RTL korunur | Recovery handoff yetkisi, precedence, idempotency ve başarı/başarısızlık terminal sözleşmesi onay bekler |
| S9-POL-06 | Monitoring acknowledgment explicit incident ID + note ister; stop/cancel/failed recovery'yi çözmez; mission resume değildir | Yeni incident kaynakları, escalations ve yetkili operatör/kanıt kaydı onay bekler |

## Failure ve recovery durumları

Bütün yeni olaylar sentetik/caller-declared girdidir. Model fiziksel fault
algılamaz; state'i değiştirmez ve hiçbir automatic flight action üretmez.

| Olay | Bugünkü kanıt / mevcut davranış | Açık öneri / onay gerektiren konu |
|---|---|---|
| Connection loss | FlightSupervisor CONNECTION_LOST raporlayabilir; incident latched kalır | ArduPilot failsafe davranışı, supervision owner ve bağlantı yeniden gelince otorite; SR-001 SITL kanıtı gerekli |
| Timeout | TELEMETRY_TIMEOUT ve runtime timeout/overdue tanıları var | Total deadline, bloke OS çağrısı preemption sınırı, aktif görevde sorumlu ve eylem; süre tahmin edilmez |
| Stale telemetry | Yerel receipt tazeliği kontrol edilir, source age doğrulanmaz | Queue/replay/source-generation age kabulü; geciken receipt uçuş izni olamaz |
| Invalid position | Snapshot/source/timing tutarlılığı kontrol edilir; route ilerletilmez | Position kaybında aktif davranış ve reference recovery; GPS/EKF sağlığı varsayılmaz |
| GPS/EKF loss | FlightObservation sağlık alanı yok; UNAVAILABLE | Hangi mesaj, validity, eşik, histerezis ve operatör tepkisi kullanılacak? |
| Low battery | Uçuş snapshot'ında batarya sağlık kanıtı yok; UNAVAILABLE | Ölçüm kaynağı, yük/rezerv ve alarm eşikleri ile fiziksel eylem onay bekler |
| Sensor failure | Passive sensor contract fiziksel sağlık kanıtı değildir | Sensor-role/mission dependence, degradation ve fault acceptance sorumlusu belirlenmeli |
| Waypoint arrival timeout | Standalone blocking utility timeout üretebilir; yeni model onu çağırmaz | Dwell/deadline ve abort/hold/retry seçenekleri onay bekler; timeout başarı/arrival sayılmaz |
| Operator cancellation | Mevcut pre-ARM mantıksal CANCELLED ve post-ARM operator sınırları korunur | Aktif execution için fiziksel sonlandırma/handoff; yeni LAND/RTL/DISARM kararı yok |
| Shutdown during preparation | Mevcut stop checkpoints yeni startup işini engeller; terminal durum korunur | Devam eden blocking çağrıyı zorla kesme garantisi yok; cleanup owner belgelenmeli |
| Shutdown during proposed execution | Canlı execution uygulanmadı; mevcut RUNNING bağlamında yerel kapanış operator gereksinimini bildirir | Flight owner transfer ve supervision sürekliliği onay bekler; gözlemi kapatmak uçuşu sonlandırmaz |
| Recovery already in progress | Model conflict raporlar; ikinci çağrı yok; mevcut recovery lock korunur | Devam eden recovery'yi cancel/override etme yetkisi veya zorla kesme politikası onay bekler |
| Conflicting intervention | Pending incident otomatik acknowledge edilmez | Precedence, audit ve insan otoritesi sınırı; healthy receipt pending incident'i silemez |

## Sorumluluk ve kapanma kapısı

CONTRIBUTING'e göre mission/controller/failsafe entegrasyonu Fatma; route,
waypoint, navigation ve sensing algoritmaları Tuğçe kapsamındadır. Arayüz/SITL/
güvenlik testleri ortak kapsamdır. Bu sahiplik dağılımı yeni operasyonel politika
onayı veya atanmış formal approval owner değildir. Her açık politika için açık
karar, kabul koşulu, sorumlu ve yetkili kanıt gerekir. FR-001, SR-001–SR-004
Proposed durumları değiştirilmedi. Step 9 tamamlanmış sayılmaz.
