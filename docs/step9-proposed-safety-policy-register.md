# Step 9 — Proposed Safety Policy Register

> Publication copy: historical development context is retained; local audit paths/attachments are omitted. Current PR-tree validation: [publication evidence](publication/step13-validation.json). Operational flight was not tested.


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

## Batch B — Ayrıntılı operasyonel politika analizi, 22.12.2026

Aşağıdaki altı kayıt **Proposed** kalır. Uygulanan metadata doğrulaması ve pasif
assessment mekanizması fiziksel eylem onayı değildir. ADR-012'nin mevcut Accepted
sınırları değiştirilmedi. Sayısal flight threshold veya yeni LAND/RTL/DISARM seçimi yok.

### S9-POL-01 — Hazırlık ve execution giriş yetkisi — Proposed

| Alan | Analiz |
|---|---|
| Trigger | Preparation veya start isteği; tekrar start; terminal state; preparation sırasında stop |
| Required evidence | IDLE/READY uyumu, closed/busy/cancel/shutdown bayrakları, mevcut SITL/ground/disarmed kanıtı; gelecekte ownership/GPS/EKF/authorization |
| Current behavior | Preparation API ve stop checkpoints korunur; unsupported start erken NotImplementedError, READY korunur; sağlıklı label ile çelişkili observation kabul edilmez |
| Proposed behavior | Active start için bağımsız operational inhibit/authorization ve her prerequisite'in kaynak/yaş kabulü tanımlanmalı |
| Responsible module | MissionCoordinator/MissionManager/DroneController; mimari entegrasyon Fatma, ortak safety review |
| Safety implications | READY fiziksel güvenlik kanıtı değildir; unsupported ret recovery başlatmaz; unknown kanıt izin olamaz |
| Required approval | Active start politikası, kabul koşulları ve otorite sahibi açık onay bekler |
| Deterministic tests | test_mission_start_boundary.py; test_shutdown_during_each_preparation_phase_stops_later_calls; test_direct_eligibility_cannot_hide_existing_startup_gaps |
| Required SITL validation | Ayrı yetkili preflight/start/stop/failsafe senaryoları; flight-producing bölüm bu batch'te çalıştırılmadı |

### S9-POL-02 — Route, arrival ve completion — Proposed

| Alan | Analiz |
|---|---|
| Trigger | Route/waypoint değişimi, passive arrival değerlendirmesi, deadline, progression/completion önerisi |
| Required evidence | Ordered numeric route snapshot, baseline, index, clock epoch/frame/home metadata, expected system/component, current receipts/report, explicit tolerances/deadline; gelecekte stable dwell/end-state |
| Current behavior | Yeni integration adapter mevcut Route/Waypoint/has_reached_waypoint API'lerini kullanır; route değişiminde/stale/provenance mismatch durumunda veri sunmaz; proximity başarı/arrival değildir |
| Proposed behavior | Command authority, hedef sürümü/identity, frame/home, dwell/deadline/retry ve mission end-state tanımlanmalı; index ilerlemesi veya continuation seçilmedi |
| Responsible module | integration.navigation_review pasif entegrasyon; navigation algoritmaları Tuğçe'ye ait ve değişmedi; agreement ortak |
| Safety implications | Mutable route snapshot'ı atomic değildir; receipt-current source-current değildir; timeout görev başarısı olamaz |
| Required approval | Route feasibility/airspace, coordinate reference, tolerans/dwell/deadline ve completion acceptance ayrı onay bekler |
| Deterministic tests | test_navigation_review.py; route mutation, deadline boundary, source mismatch, missing position ve no-flight AST testleri |
| Required SITL validation | Route/arrival/deadline, mod/target loss ve mission end-state; active waypoint senaryoları ayrı flight authorization ister |

### S9-POL-03 — Connection, telemetry ve sağlık kaybı — Proposed

| Alan | Analiz |
|---|---|
| Trigger | Connection loss, timeout, stale telemetry, invalid position, GPS/EKF loss, low battery veya sensor failure |
| Required evidence | Existing SafetyReport/receipt times, validated source/snapshot; GPS/EKF/battery/sensor için mesaj, saat, sağlık eşiği ve histerezis henüz tanımlı değil |
| Current behavior | Supervisor mevcut olayları raporlar; yeni ortak validation bozuk count/time/snapshot'ı healthy saymaz; GPS/EKF/battery fiziksel sağlık kanıtı UNAVAILABLE kalır |
| Proposed behavior | Fault-specific owner/precedence ve fiziksel tepki tanımlanmalı; ayrı ArduPilot failsafe kanıtı gerekli; otomatik continuation/LAND/RTL/DISARM seçilmedi |
| Responsible module | FlightSupervisor gözlem, DroneController tek mevcut reader, MissionCoordinator diagnostics; health producer anlaşması ortak |
| Safety implications | Connection loss ve outbound GCS heartbeat kaybı aynı olay değildir; bloklu I/O timeout ile zorla kesilmez; labels authentication değildir |
| Required approval | Fault eşikleri, clock/source-age bütçeleri, failsafe profili ve sorumluluk devri |
| Deterministic tests | test_observation_consistency.py; event/state matrix; test_data_availability_never_overrides_system_safety_context connection/ownership/stale/prior-incident senaryoları |
| Required SITL validation | Firmware/parameter kayıtlarıyla inbound loss/outbound heartbeat loss, stale/replay, GPS/EKF ve diğer fault injection; uçuş/failsafe tetikleme ayrı yetki ister |

### S9-POL-04 — Cancellation ve shutdown — Proposed

| Alan | Analiz |
|---|---|
| Trigger | Kullanıcı cancel/stop/shutdown; preparation içinde veya proposed active execution sırasında; duplicate stop |
| Required evidence | Mission state, gerçek ARM/recovery geçmişi, stop/closed bayrağı, operator incident ve transport owner |
| Current behavior | Pre-ARM logical cancel; duplicate cancel terminal state'i değiştirmeden reddedilir; monitoring cancel'dan sonra devam edebilir; local stop/shutdown idempotent; post-ARM/active/recovery operator sınırı korunur |
| Proposed behavior | Active flight owner transfer/termination ve gözetim sürekliliği kabul sözleşmesi tanımlanmalı; model READY'den ARM geçmişi çıkarmıyor |
| Responsible module | MissionCoordinator lifecycle, FlightSupervisor observation close, transport sahibi; mimari Fatma |
| Safety implications | Cancel veya observer shutdown iniş kanıtı değildir; borrowed transport otomatik kapatılmaz; devam eden blocking çağrı zorla iptal edilmez |
| Required approval | Active cancellation/shutdown fiziksel policy ve yetkili owner |
| Deterministic tests | test_cancellation_keeps_monitoring_and_duplicate_cancel_is_non_destructive; test_duplicate_stop_and_shutdown_do_not_clear_intervention_or_close_transport; her preparation fazında shutdown |
| Required SITL validation | Preparation stop non-flight sınırı ve ayrıca yetkili ARM sonrası cancel/shutdown/operatör takeover; bu batch'te çalıştırılmadı |

### S9-POL-05 — Recovery handoff ve conflict — Proposed

| Alan | Analiz |
|---|---|
| Trigger | Explicit recovery, recovery failure, recovery zaten sürerken ikinci istek veya stop |
| Required evidence | Recovery attempt/in-progress/result, intervention history, connection owner, mevcut mode ve doğrulanmış landing evidence |
| Current behavior | Mevcut recovery guard ikinci girişi reddeder; yeni reviewer sadece conflict raporlar; recovery failure pending incident olarak görünür; yeni adapter recovery çağırmaz |
| Proposed behavior | Handoff owner, precedence/idempotency ve timeout/cancel sırasında sorumluluk tanımlanmalı; mevcut recovery'yi override/tekrar başlatma politikası seçilmedi |
| Responsible module | Existing Coordinator recovery guard ve Controller recovery; Supervisor reporting only |
| Safety implications | Successful recovery mission completion veya resume değildir; LAND/RTL/SMART_RTL ve unknown-state DISARM sınırları korunur |
| Required approval | Yeni fiziksel recovery davranışı ve active execution handoff sözleşmesi |
| Deterministic tests | test_existing_recovery_cannot_be_reentered_or_advanced_by_passive_review; recovery-failure integration; mevcut flight recovery/ownership testleri |
| Required SITL validation | Ayrı onayla confirmed/unconfirmed landing, failure, existing autonomous recovery ve stop during recovery; fiziksel state kanıtı gerekli |

### S9-POL-06 — Operator intervention ve acknowledgment — Proposed

| Alan | Analiz |
|---|---|
| Trigger | Latched incident, conflicting intervention, yeni healthy receipt veya explicit acknowledgment |
| Required evidence | Pending incident ID/history, operator note, current uncontested report, stop/shutdown/recovery flags |
| Current behavior | Existing explicit acknowledgment contract korunur; yeni data availability veya healthy receipt pending incident'i silmez; yeni model acknowledge etmez |
| Proposed behavior | Yetkili operatör kimliği, audit retention, escalation/precedence ve yeni incident kaynaklarının kabulü tanımlanmalı |
| Responsible module | MissionCoordinator diagnostics; operator/application owner ayrıca belirlenmeli |
| Safety implications | Diagnostic acknowledgment flight permission veya başarısız recovery'nin temizlenmesi değildir |
| Required approval | Operator authority/audit/escalation ve gelecekteki resume koşulları |
| Deterministic tests | prior-incident integration; mevcut acknowledgment/latching testleri; event conflict matrix |
| Required SITL validation | Ayrı yetkili healthy-after-fault, explicit acknowledgment, takeover ve failsafe authority senaryoları; yazılım testleri operasyonel kabul değildir |
