# Step 13 — System Integration and Simulation Readiness Plan

> Publication copy: historical development context is retained; local audit paths/attachments are omitted. Current PR-tree validation: [publication evidence](publication/step13-validation.json). Operational flight was not tested.


22.12.2026. Resmî başlık: **System Integration and Simulation**.
Bu batch yalnız safe preparation, passive compatibility ve mock integration
hazırlığını uygular. **Step 13 tamamlanmadı; live/flight simulation başlatılmadı.**
Step 9'un active execution ve operasyonel kabul engelleri açık kalır.

## Hazır olan yazılım kapsamı

`tests/test_passive_system_integration.py` içindeki FakeSystem fixture mevcut
Coordinator/Supervisor/Ownership ile deterministic clock, fake Controller,
synthetic position/route ve Step 11/12 veri sözleşmelerini birleştirir. Fixture
non-flight snapshots üretir, teardown yerel shutdown uygular. Gerçek MAVLink
fabrikası mevcut autouse fixture ile blokludur. Yeni reader veya background worker yok.

## Entegrasyon test matrisi

U: deterministic unit; M: mock integration; N: non-flight SITL planı;
F: flight-producing SITL (ayrı açık yetki gerekli); H: hardware (ayrı kapsam/yetki).

| Bileşen | U/M bu batch'teki kanıt | N — hazırlanmış, çalıştırılmadı | F/H — çalıştırılmadı, bağımlılıklar açık |
|---|---|---|---|
| ArduPilot/MAVLink connection | Ownership loss, fake connection error, borrowed transport'un kapanmaması; existing Controller tests | Ayrı simulator instance/port ve firmware/parameter envanteri; pasif heartbeat/source gözlemi | ARM/TAKEOFF/failsafe/disconnect uçuş senaryoları ayrı yetki ve safety plan |
| Telemetry | Counter/time/snapshot consistency, invalid/foreign/stale reports ve healthy label reddi | Tek reader, local receipt clock ve source identity kayıtları | Source generation age/replay/queue gecikmesi ve gerçek yük kanıtı |
| Mission management | Early unsupported guard, READY korunması, duplicate start/cancel/stop ve preparation shutdown | Yalnız yetkili non-flight preflight sınırı; start_mission çalıştırılmaz | Active start/end-state/flight-policy onayı olmadan RUNNING kabulü yok |
| Navigation | Existing route/waypoint/proximity, mutation/baseline, index, deadlines ve provenance | Kaydedilmiş veya sentetik pasif position feed karşılaştırması | Waypoint commands/arrival dwell/timeout recovery ayrı karar/yetki |
| Sensors | PositionSnapshot → SensorObservation original receipt/source korunur | Gerçek producer agreement, units/clock declaration doğrulaması | Sensor-specific fault/calibration ve fiziksel health kabulü |
| Precision landing interfaces | Synthetic PerceptionResult → strict target availability; dock disabled | Frame/unit/clock agreement ve non-actuating cached envelopes | Target tracking/landing/dock actuation ayrı sensing/policy/hardware kapsamı |
| FlightSupervisor | No control authority, malformed data invalid, healthy-after-fault latch | Tek cooperative poll ve closed/busy telemetry kayıtları | Sürekli gözetim, bloke I/O ve failsafe precedence kanıtı |
| Failsafe behavior | Sentetik loss/event diagnostics ve no automatic action | Mevcut failsafe parameters salt okunur kaydı; tetikleme yok | GCS heartbeat/connection/GPS-EKF fault injection uçuş yetkisi ve kabul koşulları ister |
| Shutdown/cleanup | Her preparation fazında stop; monitoring continuity; repeat shutdown/stop; transport ownership korunur | Non-flight lifecycle owner/cleanup trace | Active-flight shutdown/operator handoff ayrı onay ve fiziksel state kanıtı |

## Giriş ve çıkış kapıları

1. Bu batch'in deterministic/mock kapsamı hazırdır; tam regression tek bilinen
   unsupported RUNNING testi nedeniyle yeşil değildir. Exact evidence yereldir.
2. N koşuları da çalıştırılmadı: simulator adresi/sürümü, process/transport sahibi,
   log hedefleri ve non-flight sınırı somutlaştırılarak ayrıca yürütülmelidir.
   N testi ARM/TAKEOFF/mission-start komutu içermemelidir.
3. F/H koşularından önce active policy, pre-ARM authorization, route/dwell/deadline,
   source-age ve safety owner kararları onaylanmalı; risk/abort/observer planı ve
   ayrı yetkilendirme bulunmalıdır. Bu plan otomatik flight authorization değildir.
4. Step 13 completion için onaylı acceptance criteria, uygun simulator/hardware
   kanıtı, açık fault policy kararları ve sistem-level review gerekir. Mock PASS
   fiziksel safety, landing veya perception doğrulaması olarak kullanılamaz.

## Çalıştırılan / çalıştırılmayan ayrımı

Bu batch U/M testleri, pytest regression ve statik kalite kontrollerini çalıştırdı.
N/F/H koşularının hiçbiri çalıştırılmadı; başarılı veya Verified olarak işaretlenmedi.
Step 11/12 passive AVAILABLE yalnız data availability'dir; mission continuation
veya precision landing approval değildir. Mevcut Step 9 guard korunur.
