# Step 11 — Gereksinim ve test izlenebilirliği

> Publication copy: historical development context is retained; local audit paths/attachments are omitted. Current PR-tree validation: [publication evidence](publication/step11-validation.json). Operational flight was not tested.


22.12.2026. Kriterler yerel yazılım kabul ölçütleridir; Space SRS Approved/Verified
statüsü verilmez. Mevcut S11-P kimlikleri korunur. 296 hedefli test exit 0;
1421 geçti / 1 bilinen Step 9 hatası / 127 subtest, tam regresyon exit 1.
Kaynak: kullanıcının Step 11/12 talimatı, Roadmap 11 ve aşağıdaki gerçek testler.
Yollar repo köküne göredir; tamamının mutlak kökü raporda verilmiştir.

| ID | Beklenen davranış | Modül | Test | Gerçek sonuç | Sınır | Sınıf |
|---|---|---|---|---|---|---|
| S11-P001 | Kimlik, scalar payload ve açık eksik/hata durumları immutable | sensors/contracts.py | tests/test_sensor_contracts.py::test_snapshot_and_nested_values_are_immutable_and_detached_from_list | PASS | Fiziksel health ölçmez | Implemented and verified |
| S11-P002 | Geçersiz sayı ve boş unit metadata reddi | sensors/contracts.py | tests/test_sensor_contracts.py::test_nonfinite_or_unrepresentable_scalar_is_value_error; test_measurement_metadata_rejected | PASS | Birim ontolojisi/kalibrasyon tanımlı değil | Implemented with limitations |
| S11-P003 | Receipt ile source saatleri ayrıdır | sensors/contracts.py | tests/test_sensor_contracts.py::test_finite_source_time_does_not_prove_source_freshness | PASS | Source age doğrulanmaz | Implemented with limitations |
| S11-P004 | Mevcut konum formatı kaynak/zaman/birim kaybetmez | sensors/adapters.py | tests/test_sensor_adapters.py | PASS | GPS veya uçuş geçerliliği iddiası yok | Implemented and verified |
| S11-P005 | Processing/sonuç kimliği ve hata tutarlılığı | perception/contracts.py | tests/test_perception_contracts.py::test_inconsistent_result_rejected; test_processing_clock_order_rejected | PASS | Algoritma çalıştırmaz | Implemented and verified |
| S11-P006 | Provenance immutable; tekrarlı kaynak anahtarı reddedilir | perception/contracts.py | tests/test_perception_contracts.py::test_repeated_source_identity_never_implies_fusion; test_nested_processing_result_and_availability_are_immutable | PASS | Etiketler kimlik doğrulaması değildir | Implemented with limitations |
| S11-P007 | Yeni çıktı eski input yaşını yenilemez | perception/contracts.py | tests/test_perception_contracts.py::test_new_processing_or_delivery_never_rejuvenates_old_sensor_receipt | PASS | Receipt/processing yaşı ölçülür | Implemented and verified |
| S11-P008 | Bağımsız kaynaklar korunur; seçim/füzyon yok | perception/contracts.py | tests/test_perception_contracts.py::test_independent_sources_keep_identity_time_and_measurement_clock_without_priority | PASS | Kaynak öncelik politikası yok | Implemented and verified |
| S11-P009 | İptal/shutdown/hata/ownership uçuş otoritesine dönüşmez | sensors/adapters.py; perception/contracts.py | tests/test_perception_integration.py::test_current_perception_never_bypasses_runtime_fault_or_lifecycle; test_healthy_new_data_cannot_acknowledge_prior_operator_intervention | PASS | Coordinator'a runtime hook eklenmedi | Implemented and verified |
| S11-P010 | Scalar model image buffer reddeder; donanım I/O yok | sensors/contracts.py; perception/contracts.py | tests/test_perception_contracts.py::test_image_buffers_are_not_scalar_measurements; tests/test_perception_integration.py::test_no_new_transport_calls_threads_or_active_import_connections | PASS | Frame API değildir | Implemented and verified |
| S11-P011 | Kamera frame formatı ve buffer ömrü tanımlanır | — | — | NOT IMPLEMENTED | Producer/gereksinim yok | Blocked |
| S11-P012 | Canlı driver/CV/füzyon/kalibrasyon | — | — | NOT RUN | Tuğçe algoritmaları/donanım kapsamı | Out of scope |
| S11-P013 | Kaynak saati yaşı doğrulanır | — | — | NOT IMPLEMENTED | Clock mapping ve restart/replay politikası yok | Blocked |
| S11-P014 | Step 9 execution/recovery/SITL | autonomy/mission_coordinator.py (değişmedi) | tests/test_mission_coordinator.py::test_start_mission_succeeds_after_flight_verification | FAIL, guard korundu | Operasyonel kapı açık | Out of scope |
| S11-P015 | Formal kabul | — | — | PENDING | Geliştirme yetkisi formal kabul değildir | Blocked |
| S11-P016 | Git teslimi | — | — | NOT EXECUTED | Kullanıcı açıkça yasakladı | Out of scope |

Yeni bağımsız arayüz çalışmasını engelleyen açık Step 11 kaynak kusuru bulunmadı.
S11-P011/013 fiziksel ve semantik kapsam bağımlılıklarıdır; mevcut scalar API'nin
yerine sahte frame/source-clock doğrulaması eklenmez.

## Combined Validation Update — 25.12.2026

Baseline: a74da1b. GitHub Actions: success.

- S11-P011: Offline frame reading, timestamped video frames,
  and local receipt-age assessment are implemented.
  Decoded NumPy pixel buffers remain mutable by design.
  Physical camera buffer ownership is still unresolved.

- S11-P013: Local receipt and processing durations are measured.
  Actual camera capture timestamps and source age are unverified.

Physical sensor acceptance remains open.
