# Step 10 — Gereksinim ve Test İzlenebilirlik Matrisi

> Publication copy: historical development context is retained; local audit paths/attachments are omitted. Current PR-tree validation: [publication evidence](publication/step11-validation.json). Operational flight was not tested.


19.12.2026. NAV10-001…013, önceki önerinin yerel kabul inceleme kimlikleridir.
Aşağıdaki "verified" sınıfları yazılım kanıt değerlendirmesidir; Space SRS
gereksinimlerine resmî Approved/Verified durumu verilmez. Kullanıcı pasif Step 10
kapsamını bu görüşmedeki Step 11.1 talimatında kabul etti; operasyonel kabul değildir.

Güncel yayımlanmış baseline `b2dcd1d38a81748765ff4fc6f66de621d7d26ebe`,
PR #21 taslak / main hedefli / merge edilmemiştir. Son Step 10 birleşik kanıtı:
1125 geçti, 1 bilinen hata; 127 subtest geçti (exit 1). Hedefli 757 geçti (exit 0).
Ruff/mypy(50 dosya)/compileall/whitespace temiz. Step 9 ve operasyonel riskler açık.
Tarihsel test dosyaları değiştirilmez; aşağıdaki eski completion sayıları kendi
koşularına aittir. Step 11.1 sonuçları ayrı raporda tutulur.

| Kimlik | Ölçülebilir kriter | Kaynak ve test kanıtı | Yazılım değerlendirmesi |
|---|---|---|---|
| NAV10-001 | ±90/±180 kapsayıcı; hemen dışı/type/bool/NaN/inf reddi | coordinate_validation; test_coordinate_validation; test_navigation_completion.test_immediately_outside_coordinate_limits ve test_all_exact_coordinate_corners | Implemented and verified |
| NAV10-002 | Hedef sonlu/pozitif; ölçüm sıfır/negatif; home-relative birimler | waypoint/position; test_waypoint, test_position, test_navigation_numeric_overflow.test_measured_altitude_and_target_altitude_rules_remain_distinct | Implemented but limited — operasyonel üst sınır/home kimliği yok |
| NAV10-003 | Ekleme sırası/identity/tuple korunur; boş/duplicate rota desteklenir | route; test_route; test_empty_duplicate_routes_identity_and_valid_mutation_are_preserved | Implemented and verified |
| NAV10-004 | Mutated hedef ekleme/okuma/varışta yeniden doğrulanır; eski tuple atlayamaz | validated_waypoint_values; test_mutated_target_is_rejected_at_every_consumption; test_missing_mutated_target_field_is_a_value_error; test_arrival_uses_the_validated_captured_values | Implemented and verified — concurrent mutation atomikliği kapsam dışı |
| NAV10-005 | Küresel mesafe sonlu/nonnegative/simetrik; kutup/antipod/antimeridyen sınanır | distance; test_distance; test_polar_and_antipodal_distance; test_distance_symmetry_and_nonnegative_finite_output | Implemented but limited — operasyonel konum doğruluğu kanıtı değil |
| NAV10-006 | Ham lat/lon/relative_alt integer/source sınırları scaling öncesinde doğrulanır | DroneController mevcut observer; test_passive_navigation; test_raw_altitude_first_outside_signed_wire_range; test_snapshot_relative_altitude_first_outside_wire_range | Implemented and verified |
| NAV10-007 | Snapshot immutable; özgün receipt zamanı korunur; source-age iddiası yok | FlightObservation/PositionSnapshot; test_valid_position_preserves_identity_time_and_relative_altitude; test_immutable_snapshot_and_independent_legacy_position | Implemented but limited — source-time/GPS/home kalitesi yok |
| NAV10-008 | Eksik/bozuk/eski gözlem kullanılabilir konum vermez | observation_adapter/runtime_availability; missing/expired/malformed tests; test_corrupt_legacy_receipt_time_is_never_fresh | Implemented and verified |
| NAV10-009 | Stop/cancel/shutdown/pending intervention/BUSY/late sonuçları konumsuzdur; sağlıklı veri latch'i temizlemez | test_navigation_runtime_availability (42 test); test_mission_runtime_supervision; test_pending_intervention_survives_healthy_recovery_until_explicit_ack | Implemented and verified |
| NAV10-010 | ±10**400 finiteness overflow domain ValueError/runtime INVALID olur; type sözleşmeleri korunur | numeric_validation; test_navigation_numeric_overflow (221 test) | Implemented and verified |
| NAV10-011 | Yeni reader/komut/state transition yok; execution guard korunur | test_passive_navigation, test_telemetry_ownership, runtime state assertions; AST/hash doğrulaması | Implemented and verified |
| NAV10-012 | Hedefli kontrollerde ek hata yok; tam regresyon hataları açık sınıflanır | pytest/Ruff/mypy/compileall/format/whitespace çıktıları | Blocked by Step 9 — tam yeşil regresyon yok; Step 10 kontrolleri geçiyor |
| NAV10-013 | Test komutu/exit/source hash/metadata ve review kapsamı izlenebilir | step10-evidence/completion/results.json, review-verification.json ve step10-evidence/reconciliation/results.json | Implemented and verified — uzlaştırılmış baseline yayımlandı; pasif kapsam kullanıcı tarafından kabul edildi |

## Kanıtlar ve geçiş koşulları

- [Son komutlar, exit kodları, sürümler ve source hash'leri](step10-evidence/completion/results.json)
- [Regresyon JUnit raporu](step10-evidence/completion/pytest.xml)
- [Hedefli JUnit raporu](step10-evidence/completion/targeted.xml)
- [Kapsam, API ve koruma doğrulaması](step10-evidence/completion/review-verification.json)
- [Tamamlanma raporu](step10-completion-report.md)

İlk completion koşusu (tarihsel): hedefli 676 geçti, 72 subtest geçti; tam regresyon 1044 geçti,
1 bilinen başarısız, 72 subtest geçti. Subtest eklentisi JUnit toplamına 72
alt vakayı da ekler; ana pytest vaka sayısıyla aynı ölçü değildir.

Tam regresyonun tek hatası test_start_mission_succeeds_after_flight_verification;
Mission Execution NotImplementedError korunur. Bu test skip/xfail yapılmaz.
Kullanıcı pasif Step 10 kabulünde bu açık Step 9 bağımlılığını korudu.
Tam sistem/operasyonel kabul bu raporla sağlanmaz.

## Kapsam ve açık operasyonel kararlar

| Konu | Sınıf | Gerekli gelecek karar/kanıt |
|---|---|---|
| Operasyonel geofence/irtifa limiti | Out of current passive navigation scope | Yetkili bölge/irtifa tanımı ve ihlal davranışı; bu tur sınır uydurulmadı |
| GPS/EKF ve kaynak veri yaşı | Out of current passive navigation scope | Kullanım koşulları, metadata ve ölçülebilir kabul kriterleri |
| Home değişimi/üretim zamanı/replay/kuyruk gecikmesi | Blocked by a missing operational decision | Kimlik/zaman alanı/ret davranışı ve doğrulama yöntemi |
| Stabil varış ve aktif waypoint uçuşu | Out of current passive navigation scope | Ayrı görev yürütme, varış ve timeout/recovery politikası |
| Mission Execution ve pozitif RUNNING kabulü | Blocked by Step 9 | Ayrı onaylanmış görev yaşam döngüsü ve Step 9 test/kanıt kapısı |
| SITL uçuş/failsafe ve donanım | Out of current passive navigation scope | Ayrı yetkilendirme ve gerekli operasyonel doğrulamalar |

Bu sınıflamalar fiziksel risk kabulü değildir. FR-001 ve SR-001–SR-004 Proposed
kalır. Ölçülmeyen coverage veya güvenlik puanı raporlanmaz.
