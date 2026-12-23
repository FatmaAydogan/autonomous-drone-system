# Step 9 — Mission Execution Lifecycle Contract

> Publication copy: historical development context is retained; local audit paths/attachments are omitted. Current PR-tree validation: [publication evidence](publication/step13-validation.json). Operational flight was not tested.


22.12.2026. Bu sözleşme mevcut davranışı ve gelecek için önerilen davranışı
ayırır. **Step 9 tamamlanmadı; autonomous execution etkin değildir.**

## Kaynaklar ve yetki sınırı

CONTRIBUTING, MissionManager, MissionCoordinator, DroneController,
FlightSupervisor, TelemetryOwnership, execution_review, mevcut arrival/route
arayüzleri ve Step 9 raporları incelendi. Space belgeleri salt okunur incelendi:

- [Development Roadmap](https://chatgpt.com/space/page_b6cd96cde2a48191a9f4a64d4d212728), sequence 1.
- [System Architecture](https://chatgpt.com/space/page_20a2b3c307f88191a7cbd1576cd5f916), sequence 2.
- [Requirements](https://chatgpt.com/space/page_f9a166ed3620819192c6844976df33ef), sequence 3.
- [Technical Decisions / ADR-012](https://chatgpt.com/space/page_65db5d96aae08191a2aeb3aa4b0caac4), sequence 2.

ADR-012 Accepted yalnız gözlem/raporlama, mevcut failsafe'leri koruma ve
operatör yetkisi sınırları içindir. FR-001 ve SR-001–SR-004 Proposed kalır.
Space'in eski roadmap durumu mevcut yerel Step 10/11/12 işlerini değiştirmez.
Bu çalışmada Space, gereksinim statüsü veya operasyonel onay değiştirilmedi.

## Uygulanmış davranış ve gelecek sözleşmesi

| İşlem | Bugün uygulanmış davranış | Gelecek önerisi / açık bağımlılık |
|---|---|---|
| Hazırlık | Manager IDLE → READY; Coordinator connect, SITL, ON_GROUND + DISARMED doğrulaması ve stop checkpoint'leri; hata READY/RUNNING'den FAILED kaydedebilir, terminal durum korunur | READY tek başına operasyonel uçuş hazırlığı değildir; GPS/EKF ve politika onayı ayrı |
| Eligibility | Saf review mevcut snapshot'ları ve caller-declared kanıtı inceler; hiçbir canlı nesneyi yönetmez | Yeni pozitif sonuç bir izin veya cache lease değildir |
| Unsupported start | Closed/busy/state/altitude kontrolleri; geçerli READY isteği erken NotImplementedError ile reddedilir; READY/failure_reason/monitoring/ownership korunur | Guard ancak ayrı onaylı execution uygulaması ve kabul kanıtı ile yeniden değerlendirilebilir |
| Execution start | Coordinator RUNNING üretmez; MissionManager.start yalnız mantıksal geçiş API'sidir | Gelecek READY → RUNNING fiziksel start authorization, sağlık, gözetim ve route sözleşmesi ister |
| Waypoint progression | Route sırası okunabilir; execution komutu, index ilerletme veya mission upload yok | Gelecek RUNNING bağlamında ancak onaylı arrival/deadline/command-authority ile tartışılabilir |
| Arrival verification | Mevcut saf proximity fonksiyonu sayısal toleransları kontrol eder; kendi başına dwell/stability/mission completion kanıtı değildir | Home/frame, tazelik, kaynak yaşı, dwell, deadline ve toleranslar onay bekler |
| Completion | MissionManager.complete yalnız RUNNING → COMPLETED mantıksal API'si; Coordinator çağırmaz | Son waypoint yakınlığı yeterli değildir; görev ve fiziksel end-state kabul sözleşmesi gerekir |
| Cancellation | READY ve ARM denemesi/recovery yoksa mantıksal CANCELLED; aktif uçuş/ARM/recovery durumunda stop kaydı ve MissionPolicyRequired | Yeni LAND/RTL/DISARM politikası seçilmez; iptal iniş kanıtı değildir |
| Operator intervention | Pending incidents explicit acknowledge'a kadar kalır; sağlıklı yeni receipt bunları silmez; acknowledge görevi başlatmaz | Yeni olay modeli acknowledge çağırmaz veya öneriyi onaylanmış saymaz |
| Shutdown | Yerel izleme/supervisor kapanır, startup inhibit edilir; borrowed transport kapanmaz; aktif uçuş/recovery'de operatör gereksinimi bildirilir | Fiziksel uçuş sonlandırma politikası ayrı onay ister |
| Execution failure | Unsupported ret bir execution failure değildir; otomatik FAILED kaydı yok; mevcut preparation/recovery tanıları korunur | Connection/GPS/battery/sensor/arrival failure eylemleri aşağıdaki register'da açık |
| Recovery handoff | Mevcut açık recovery işlevleri ayrı sorumluluktur; yeni model bunları çağırmaz | Handoff yetkisi, öncelik, idempotency ve transport sahibi onaylanmalı; ikinci recovery başlatılmaz |

`prepare_mission()` tamamen I/O'suz değildir: bağlantı kurabilir ve mevcut
preflight telemetry interval isteğini gönderebilir. Bu davranış değiştirilmedi.
Yeni model ise bu fonksiyonu bile çağırmaz. Controller'ın ayrı açıkça çağrılan
arm/takeoff/land/recovery işlevleri global olarak kapatılmadı.

## Saf model ve arayüzler

`autonomy/execution_lifecycle.py` canlı sisteme bağlanmaz:

- `ExecutionEvidence`: VERIFIED / UNVERIFIED / UNAVAILABLE / FAILED durumlu,
  immutable, caller-declared ek kanıtlar. Varsayılanlar hiçbir şeyi onaylamaz.
- `review_execution_eligibility(...)`: mevcut `review_execution_preconditions`
  kontrollerini yeniden kullanır; route için mevcut `Route.get_waypoints()`
  doğrulamasını tüketir. Structured `PrerequisiteGap` tuple döndürür.
- `review_lifecycle_event(...)`: sentetik bir olay ve mevcut MissionState adının
  tartışılabilir bağlam uyumunu raporlar. Canlı state okumaz veya geçiş uygulamaz.
- `LifecycleEligibility.execution_enabled` ve event review'nun aynı özelliği
  **her zaman False**; `transition_applied` **her zaman False**.

```mermaid
flowchart LR
    S[Caller snapshots and explicit now] --> E[Eligibility review]
    E --> R[Existing execution review]
    E --> N[Existing route validation]
    E --> D[Immutable gaps and blockers]
    C[Synthetic event and MissionState] --> V[Event compatibility review]
    V --> P[Diagnostics and policy reference]
```

Bu bir state machine değildir: next_state, waypoint cursor, event history,
worker, live MissionManager referansı veya dispatch/action callback'i yoktur.
Aynı girdiler aynı sonucu verir; tekrarlı istek önceki incident'i temizlemez.

## Olay/state uyumluluğu — yalnız danışma modeli

| Olay | Modelde uyumlu tartışma bağlamı | Sonuç sınırı |
|---|---|---|
| PREPARATION | IDLE | Mevcut preparation API'si kullanılmalı; model hazırlamaz |
| EXECUTION_REQUEST | READY | MISSION_EXECUTION_UNSUPPORTED |
| WAYPOINT_PROGRESSION, ARRIVAL_VERIFICATION, MISSION_COMPLETION | RUNNING | Önerilen sözleşme onaysız; state değiştirilmez |
| Connection/timeout/stale/invalid-position/GPS-EKF/battery/sensor/arrival-timeout | READY veya RUNNING | Fault policy approval required; fiziksel fault algılamaz |
| CANCELLATION, RECOVERY_HANDOFF | READY veya RUNNING | İptal veya recovery uygulamaz |
| SHUTDOWN, OPERATOR_INTERVENTION | Tüm mevcut MissionState değerleri | Terminal state'i overwrite etmez; acknowledge yok |

Uyumsuz bağlam INCOMPATIBLE_MISSION_STATE üretir. Recovery/intervention
bayrakları bütün olaylarda görünür kalır. Model ARM geçmişini almadığı için
READY durumundan pre-ARM veya grounded sonucu çıkarmaz; cancellation/shutdown
incelemesinde ARM_HISTORY_UNVERIFIED_USE_EXISTING_LIFECYCLE_API raporlanır.
RUNNING veya recovery bağlamında operatör gereksinimi açıkça gösterilir.

## Execution preconditions ve doğrulama sınırları

| Koşul | Mevcut kanıt / model davranışı | Sınır |
|---|---|---|
| Connection ownership | TelemetryOwnership cooperating okuyucuları korur; yeni reviewer claim/release yapmaz; default UNVERIFIED | Bağlantı varlığı veya gelecekte exclusive ownership ispatlanmaz |
| GUIDED ve armed | ExecutionReview mevcut observation ve startup declared booleans inceler | Snapshot fiziksel komut kabulü veya kaynak kimlik doğrulaması değildir |
| Receipt freshness | Explicit monotonic now, startup/receipt/report yaşları ve monitoring deadline kontrolü tekrar kullanılır | Source-generation age ve replay/queue gecikmesi default UNVERIFIED |
| Altitude | Validated PositionSnapshot, home-relative hedef ve caller tolerance kontrolü | Tolerance sayıları operasyonel onay değildir; home/frame default UNVERIFIED |
| GPS / EKF | Mevcut FlightObservation alanları yok; ayrı ayrı UNAVAILABLE | Position varlığı GPS/EKF sağlığı olarak yorumlanmaz |
| Position | Source identity, scalar/snapshot tutarlılığı ve receipt zamanı mevcut reviewer ile kontrol edilir | GPS quality, reference doğruluğu veya authenticated identity kanıtı yok |
| Waypoint / route | Mevcut sayısal validasyon; missing → UNAVAILABLE, empty/mutated-invalid → FAILED | Airspace, engel, kinematik uygunluk, route feasibility veya dwell kontrolü yok |
| Intervention | Mevcut pending flags/incidents re-use edilir; temizlenmez | Yeni healthy receipt geçmiş incident'i kaldırmaz |
| Failsafe | Genel aktif failsafe bilgisi mevcut snapshot'ta yok; default UNVERIFIED | GUIDED görülmesi bütün failsafe'lerin inactive olduğunu kanıtlamaz |
| Battery / sensor health | Mevcut uçuş snapshot'ı bunları doğrulamaz; default UNAVAILABLE | Step 11/12 passive arayüzleri fiziksel sensor health onayı değildir |
| Cancel / shutdown / recovery | Mevcut immutable monitoring flags ve explicit recovery bilgisi kullanılır | Başarılı recovery bile görev başarısı veya otomatik resume değildir |

Current Coordinator unsupported start GUIDED/ARM/TAKEOFF kanıtı üretmez.
Reviewer'ın pozitif startup senaryosu yalnız sentetik veya ayrı doğrulanmış
declared evidence ile kurulabilir; bu durum guard'ı aşma yolu değildir.
VERIFIED alanı yeni telemetry collector veya trust mechanism oluşturmaz.

## Girdi, hata ve kaynak sözleşmesi

Yanlış enum/type veya now/budget mevcut kurala aykırıysa TypeError/ValueError
üretilir. Route'un mevcut API'sinde sayısal/alan validasyon hataları structured
FAILED gap'e çevrilir; diğer beklenmeyen hatalar yutulmaz. Yeni model clock
örneklemez, telemetry okumaz, connection açmaz, thread kurmaz, komut göndermez.
Route yalnız bir üyelik snapshot'ıyla okunur; mutable hedeflerin eşzamanlı
çok-alan güncellemesi atomik değildir. Caller aynı gözlem anını ve home/frame'i
sağlamalı; sonuç sonra kullanılmak üzere güvenlik lease'i sayılmamalıdır.

W waypoint için route validation O(W) zaman ve mevcut tuple snapshot nedeniyle
O(W) geçici alan kullanır. Ek kanıt ve olay incelemesi sabit boyutlu O(1)'dir.
Koordinat/arrival algoritması kopyalanmadı; Tuğçe-owned kod değiştirilmedi.

## Operasyonel engeller

Execution implementation, aktif uçuş politikası, waypoint command authority,
arrival dwell/deadline, mission end-state, continuous supervision, GPS/EKF/battery
kanıtının kaynağı, source-generation age, recovery precedence, SITL failsafe
kanıtları ve formal kabul açık. Politika ayrıntıları
[Proposed Safety Policy Register](step9-proposed-safety-policy-register.md), test
eşlemesi [traceability](step9-lifecycle-requirements-traceability.md), son test
sonuçları [completion report](step9-lifecycle-safety-contract-report.md) içindedir.

## Batch A/C/D eki — 22.12.2026

Mevcut state machine ve mission-start guard korunmuştur. Ortak
`telemetry.observation_validation.observation_issues` counter/time/position
consistency'yi kontrol eder; healthy report kabulünde known mode/armed shape'i
ister, GUIDED/ARM gibi fiziksel policy seçmez. Supervisor geçersiz veriyi
INVALID_TELEMETRY sayar; Coordinator sağlıklı label altında bozuk snapshot'ı
INVALID_REPORT olarak saklar. Pending intervention mekanizması korunur.
`LifecycleEligibility.software_preconditions_met` hem startup review hem gaps
sonucunu kullanır; direct construction mevcut startup gap'ini gizleyemez.

Passive arrival/route/time/provenance integration üst katmanda
`integration/navigation_review.py` içindedir; autonomy Step 12'ye bağımlı hale
getirilmedi. READY passive preview veya supplied RUNNING state label veriyi
incelemeye yarar; live RUNNING/COMPLETED uygulanmaz. Unknown frame/clock/baseline,
stale telemetry, recovery/intervention ve timeout explicit blocker/uncertainty
üretir. Yakınlık arrival confirmation değildir. Ayrıntılar
[Navigation Integration Boundaries](passive-navigation-integration-contract.md).

Cancellation monitoring'i kendiliğinden durdurmaz. Duplicate cancel mevcut terminal
contract ile hata verir; duplicate monitoring stop/shutdown yeni flight action
veya transport close üretmez. Her preparation fazında shutdown ve recovery
reentry senaryoları mock integration ile doğrulandı. Yeni automatic policy yoktur.
Güncel sonuçlar [batch raporunda](step9-step13-batch-development-report.md).
