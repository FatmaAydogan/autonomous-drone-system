# Passive Navigation Integration Boundaries

> Publication copy: historical development context is retained; local audit paths/attachments are omitted. Current PR-tree validation: [publication evidence](publication/step13-validation.json). Operational flight was not tested.


22.12.2026 — Batch C. Uygulanan API: `integration/navigation_review.py`.
Bu katman Fatma-owned cross-module integration'dır; Tuğçe-owned navigation,
position, arrival, route ve waypoint kaynakları değiştirilmedi.

## Katman ve bağımlılık yönü

```mermaid
flowchart TD
    I[Passive integration review] --> A[Autonomy monitoring snapshots]
    I --> N[Existing navigation algorithms]
    I --> L[Step 12 clock and frame contracts]
    I --> V[Pure telemetry consistency validation]
    A --> T[Existing telemetry model]
```

Autonomy → landing_interfaces bağımlılığı eklenmedi. Mevcut mimari testi bu
sınırı denetler. Integration paketi startup hook, dispatcher, reader veya thread
çalıştırmaz. Newsrc yalnız immutable değerler ve caller snapshots tüketir.

## Arayüzler ve veri anlamı

- `RouteSnapshot(values)`: sıralı immutable numeric triples; Waypoint'ın mevcut
  doğrulamasını kullanır. Mutable Waypoint referansları veya cursor tutmaz.
- `capture_route(route)`: mevcut Route.get_waypoints ve validated_waypoint_values
  arayüzlerinden snapshot alır; üyelik/koordinatları değiştirmez.
- `ArrivalReviewRequirements`: explicit receipt-age/schedule-lateness bütçeleri,
  positive horizontal/altitude toleransları, expected MAVLink source IDs ve mevcut
  Step 12 ClockDomain/ReferenceFrame nesneleri. Operasyonel default yoktur.
- `review_arrival(...)`: monitoring, mission state, route baseline/index, explicit
  now, declared clock/frame, optional deadline ve explicit recovery flag ister.
- `ArrivalAssessment`: blockers/uncertainties, immutable route/position ve nullable
  proximity_met döndürür. arrival_confirmed/execution_enabled/source_age_verified
  her zaman False'tur. available yalnız karşılaştırılabilir receipt verisi demektir.

## Durumlar ve kanıtlar

| Durum | Uygulanan davranış |
|---|---|
| Route missing/empty/invalid | Ayrı ROUTE_UNAVAILABLE/EMPTY/INVALID; position/proximity sunulmaz |
| Waypoint validity | Numeric validation mevcut producer API'sinden; invalid index açık diagnostic veya malformed index ValueError |
| Route mutation | Membership/order/numeric coordinate farkı ROUTE_CHANGED; caller baseline açık verilmezse UNVERIFIED |
| Position missing/stale/invalid | Mevcut immutable position ve ortak consistency kontrolü; stale/invalid/nullable veri başarı olmaz |
| Source provenance | Expected system/component karşılaştırması; declared clock domain/epoch ve frame definition/origin/axes exact-match |
| Missing provenance | Clock/frame/baseline bilinmiyorsa açık blocker; metadata eşleşmesi authentication/calibration değildir |
| Monitoring | enabled/in-progress/receipt/issue, valid_until exclusive sınırı ve explicit schedule lateness kontrolü |
| Pending intervention | Flags ve pending issue/event/incident koleksiyonları korunur; acknowledgment yok |
| Lifecycle | READY passive preview ve supplied RUNNING label için data değerlendirmesi; diğer state'ler uyumsuz; state değiştirilmez |
| Cancel/shutdown/recovery | Açık blocker; data available sonucu bunları aşamaz |
| Arrival evidence | Mevcut saf has_reached_waypoint tek snapshot ile proximity üretir; stable dwell veya arrival confirmation üretmez |
| Deadline | Caller monotonic deadline; now >= deadline timeout evidence ve kullanılmaz proximity; timeout'ta flight action yok |
| No deadline | ARRIVAL_DEADLINE_UNSPECIFIED uncertainty; default timeout uydurulmaz |

Clock metadata eşleşmeden telemetry/schedule age karşılaştırılmaz. now ve deadline
caller'ın aynı monotonic origin'inde olmalıdır. Source generation age ve arrival
stability daima unverified kalır. Report/heartbeat/position local-age bütçesi
inclusive; monitoring valid_until ve arrival deadline exclusive upper sınırdır.
Güncel report eski source timestamp'ını yenilemez.

## Mutation, ownership ve hata sınırları

RouteSnapshot sayısal değer değişimini yakalar; aynı değerle object replacement,
arada değişip geri dönme veya eşzamanlı çok-alan mutasyonu atomik biçimde
ispatlanmaz. Synchronization caller sorumluluğundadır. Sonuç cache lease değildir.
Yeni katman telemetry owner'ını claim/release etmez, connection açmaz veya clock
örneklemez. Yanlış type/config ValueError/TypeError; mevcut route validation
hataları structured blocker olur. Başka beklenmeyen hatalar sessiz başarı olmaz.

Route validation/capture W hedef için O(W) zaman ve O(W) tuple alanı kullanır;
seçili waypoint proximity mevcut algoritmadan O(1) zamanla gelir. Döngü, otomatik
waypoint progression, upload, flight command veya mission completion yoktur.
Testler: test_navigation_review.py ve test_passive_system_integration.py.
