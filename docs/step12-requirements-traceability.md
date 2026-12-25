# Step 12 — Güncel kabul kriterleri ve test izlenebilirliği

> Publication copy: historical development context is retained; local audit paths/attachments are omitted. Current PR-tree validation: [publication evidence](publication/step12-validation.json). Operational flight was not tested.


22.12.2026, interface-gap devam kaydı. Kriterler kullanıcı talimatı ve Roadmap
“Hassas iniş ve opsiyonel dock arayüzü” başlığından türetilmiş yerel yazılım kabul
kriterleridir; formal Space SRS Approved/Verified değildir. 268 targeted PASS
(exit 0); 1689 full PASS / 1 bilinen Step 9 FAIL / 127 subtest (exit 1).
Kısa test isimleri aksi belirtilmedikçe tests/test_landing_exchange.py içindedir.

| ID | Kriter / beklenen davranış | Uygulama | Gerçek test/kanıt | Sonuç ve sınır | Sınıf |
|---|---|---|---|---|---|
| S12-I001 | Immutable target/frame ve özgün payload/provenance | contracts.py; exchange.py | test_strict_adapters_preserve_exact_report_identity_units_and_source_timestamps; test_new_contracts_and_envelopes_are_immutable | PASS; fiziksel target doğrulanmaz | Implemented with limitations |
| S12-I002 | Exact target/frame/processor/tam kaynak kimlikleri | contracts.py; target_data_availability | tests/test_landing_interfaces.py::test_processor_and_exact_source_set_are_required; test_unexpected_actual_source_identity_is_rejected | PASS; authentication yok | Implemented and verified |
| S12-I003 | Receipt/result yaşı ve tazelememe | Step 11 availability yeniden kullanıldı | test_age_boundary_and_reprocessing_keep_original_input_age | PASS; source age unverified | Implemented with limitations |
| S12-I004 | Dock opsiyonel/varsayılan kapalı; data only | dock_data_availability | test_optional_dock_disabled_by_default_without_source_contract_or_protocol | PASS; protocol/contact/latch yok | Implemented with limitations |
| S12-I005 | Missing/unavailable/error veri açmaz; diagnostic korunur | strict adapters + mevcut payload model | test_unavailable_statuses_need_no_fabricated_measurement_source_timestamp; test_new_data_cannot_fallback_to_earlier_healthy_result | PASS | Implemented and verified |
| S12-I006 | Invalid config/numeric/time/schema reddi | metadata constructors + Step 11/12 validation | test_invalid_times_and_budgets_are_never_assessed_as_healthy; tests/test_landing_interfaces.py::test_invalid_clock_and_budget_rejected_even_for_missing_data | PASS; finite scalar sınırlı | Implemented and verified |
| S12-I007 | Explicit cancel/shutdown ret; runtime/state değişmez | strict adapters | test_cancellation_shutdown_do_not_expose_current_or_mismatched_data; tests/test_landing_integration.py::test_passive_reports_cannot_restore_runtime_or_acknowledge_incidents | PASS; caller runtime bayraklarını sağlar | Implemented and verified |
| S12-I008 | Cached/nonblocking producer Protocol | mevcut LandingTargetSource/DockSource | tests/test_landing_interfaces.py::test_cached_protocols_are_structural_and_exceptions_propagate | PASS; gerçek acquisition/timeout yok | Implemented with limitations |
| S12-I009 | Komut/I/O/thread/reader/state transition eklenmez | landing_interfaces/*.py | tests/test_landing_integration.py::test_sources_have_no_io_imports_commands_clock_sampling_or_background_workers; runtime test | PASS; genel safety certification değildir | Implemented and verified |
| S12-I010 | Gerçek precision sensing producer ve physical frame/accuracy | — | — | NOT IMPLEMENTED; Tuğçe-owned algorithm, gerçek sensör bilgisi ve kalibrasyon gerekli | Blocked by teammate ownership |
| S12-I011 | Target loss/recovery ve verified source-clock policy | — | — | NOT IMPLEMENTED; metadata kontratı var, operasyonel politika yok | Blocked by operational policy |
| S12-I012 | Aktif landing/Mission Execution/SITL | guard değişmedi | tests/test_mission_coordinator.py::test_start_mission_succeeds_after_flight_verification | FAIL: mevcut NotImplementedError; test zayıflatılmadı | Blocked by Step 9 |
| S12-I013 | Dock donanım/protokol/interlock/actuator | — | — | NOT IMPLEMENTED; optional donanım bilgisi ve kapsam kararı yok | Blocked by missing hardware information |
| S12-I014 | CV/fusion/capture/device driver | — | — | NOT RUN; kullanıcı yetkili passive interface kapsamı dışında | Out of scope / Tuğçe-owned |
| S12-I015 | Frame definition/version, origin, ordered axes exact eşleşir | ReferenceFrame; strict adapters | test_matching_frame_label_is_insufficient_when_definition_origin_or_axes_differ; test_frame_axes_must_be_explicit_immutable_and_unique | PASS; gerçek eksen tanımının uygunluğu producer incelemesi bekler | Implemented with limitations |
| S12-I016 | Output VE her input exact quantity-name/unit; alias/convert yok | MeasurementSpec; ObservationContract; ResultContract | test_output_and_input_units_rejected_without_conversion_or_aliases; test_missing_extra_or_renamed_measurements_are_not_silently_dropped | PASS; semantik birim seçilmez | Implemented and verified |
| S12-I017 | Clock domain+epoch ve saniye; age arithmetic öncesi eşleşme | ClockDomain; target_data_availability; dock_data_availability | test_clock_mismatch_precedes_all_timestamp_arithmetic; test_timestamp_units_are_seconds_without_conversion; test_mixed_local_input_processing_clocks_rejected_at_declaration | PASS; label origin doğrulaması değildir | Implemented with limitations |
| S12-I018 | Source clock/absence explicit; farklı clocks kıyaslanmaz | ObservationContract; strict payload check | test_actual_measurement_clock_must_match_declaration_and_absence_is_explicit; test_input_contract_mismatch_is_rejected; test_strict_adapters_preserve_exact_report_identity_units_and_source_timestamps | PASS; source age doğrulanmaz | Implemented with limitations |
| S12-I019 | Unhealthy record bilinen future local timestamps reddedilir; eksik zaman uydurulmaz | strict adapters | test_known_future_local_timestamps_rejected_on_unhealthy_records; test_unavailable_statuses_need_no_fabricated_measurement_source_timestamp | PASS | Implemented and verified |
| S12-I020 | Strict yol gerçek existing monitoring snapshot ve ownership ile pasif çalışır | exchange.py; mevcut Step 11 adapter | tests/test_landing_integration.py::test_passive_reports_cannot_restore_runtime_or_acknowledge_incidents | PASS, 6 senaryo; source selection/hook yok | Implemented and verified |
| S12-I021 | Temporary script/cache publication envanterinden dışlanır | local manifest validation | temporary-script-review.json; security-integrity.json; publication-inventory.json | PASS; /tmp path komut kaydı dosya adaylığı değildir | Implemented and verified |

Donanım bilgisiyle engelli: S12-I010 physical sensor format/calibration ve S12-I013
dock cihaz/protokol/interlock. Operasyonel politikayla engelli: S12-I011 ve aktif
kullanım için S12-I012. Tuğçe-owned işler: S12-I010/I014. Schema MEKANİZMASI
S12-I015…019 uygulanmıştır; gerçek producer semantiği onaylanmış sayılmaz.
Bütün mandatory operasyonel kapılar kapanmadan Step 12 tam Completed değildir.

## Combined Validation Update — 25.12.2026

Baseline: a74da1b. GitHub Actions: success.

- Offline ArUco detection and passive perception results
  are implemented and tested.
- Validated camera calibration objects are used in standalone
  synthetic pose experiments.
- Real-camera calibration accuracy, physical measurements,
  and operational landing acceptance remain unverified.

Historical acceptance records remain unchanged.
