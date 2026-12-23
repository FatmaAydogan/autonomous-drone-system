# Step 9 / Step 13 — Local Risk Register

> Publication copy: historical development context is retained; local audit paths/attachments are omitted. Current PR-tree validation: [publication evidence](publication/step13-validation.json). Operational flight was not tested.


22.12.2026. Bu yerel risk incelemesi formal operasyonel kabul değildir. Sayısal
olasılık/şiddet puanları veya güvenlik eşikleri atanmadı. Eski risk/kanıtlar korunur.

| Yerel risk | Kanıt / etki | Bu batch'in sonucu | Durum / kapanma kanıtı |
|---|---|---|---|
| S9B-R01 — Malformed receipt healthy sayılması | False/float/None count, negatif receipt ve scalar/snapshot çelişkisi bazı yollarda RECEIPT_HEALTHY üretebiliyordu | Ortak observation_issues, Supervisor ve Coordinator kabul kontrolü; review da yeniden kullanır | Yazılım düzeyinde azaltıldı; başlangıç altkümesi 20 FAIL / 2 PASS, son regresyonlar PASS; fiziksel health kabulü değildir |
| S9B-R02 — Advisory sonuçta saklanan startup gap | Direct LifecycleEligibility construction boş gaps ile mevcut startup gap'ini gizleyebiliyordu | software_preconditions_met mevcut startup_review sonucunu da zorunlu kılar | Yazılım düzeyinde azaltıldı; execution_enabled zaten False ve öyle kaldı |
| S9B-R03 — Route mutation/proximity yanlış kullanımı | Mutable route ve yakınlık sonucu ilerleme/arrival kanıtı sanılabilir | Numeric baseline snapshot/mutation ve nullable proximity; arrival_confirmed=False | Eşzamanlı atomicity, dwell/deadline/end-state policy hâlâ açık |
| S9B-R04 — Cross-clock/home/frame varsayımı | Aynı numeric time veya frame label farklı session/origin olabilir | Mevcut ClockDomain/ReferenceFrame exact-match; mismatch'te time karşılaştırılmaz | Metadata fiziksel clock synchronization/calibration/authentication değildir; producer agreement açık |
| S9B-R05 — Source receipt ile üretim yaşı karıştırılması | Cached/replayed veri local-receipt-current olabilir | Source age unverified açık kalır; yeni processing eski receipt'i yenilemez | Source-generation age ve replay/queue SITL kanıtı açık |
| S9B-R06 — Active flight policy eksikliği | GPS/EKF/battery/sensor, timeout/cancel/recovery fiziksel eylemleri onaysız | Altı Proposed politika tam analiz edildi; yeni flight action seçilmedi | Approval owner, kabul koşulları ve yetkili SITL/hardware kanıtı gerekli |
| S9B-R07 — Monitoring availability | Cooperative tick uzun I/O/control fazlarında gecikebilir | Stale/schedule/ownership ve healthy-after-fault latching testleri; yeni consumer/thread yok | Continuous supervision ve preemption kabulü açık |
| S9B-R08 — Cleanup/stop fiziksel güvenlik sanılması | Shutdown gözlemi kapatır; cancel veya successful recovery tek başına completion değildir | Duplicate stop/shutdown, cancellation continuity ve borrowed transport owner testleri | Active owner handoff ve fiziksel end-state sözleşmesi açık |
| S9B-R09 — Mock integration operasyonel kanıt sanılması | Data AVAILABLE fiziksel perception/landing/mission izni değildir | U/M/N/F/H matrisi ve no-flight guard testleri ayrıldı | N/F/H çalıştırılmadı; Step 9/13 complete değil |
| S9B-R10 — Bilinen kabul testi çelişkisi | test_start_mission_succeeds_after_flight_verification RUNNING bekliyor | Test değişmedi; fail accurately raporlanıyor; guard korunuyor | Onaylı execution contract ve gerçek acceptance olmadan yeşile çevrilmez |

Hiçbir risk bu kayıtla global Accepted/Closed yapılmadı. Yeni dependency,
network endpoint, secret/config veya command path eklenmedi. Statik/spy testleri
ve manuel source review operasyonel safety sertifikasyonu değildir.
