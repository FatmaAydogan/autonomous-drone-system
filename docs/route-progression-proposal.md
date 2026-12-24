# Route progression proposal

Status: proposed; not implemented or approved for flight.

## Responsibility boundary

Navigation evaluates evidence for the explicitly selected waypoint.
Mission execution owns target commands, index changes and mission state.
Navigation assessment alone cannot advance or complete a mission.

## Proposed arrival evidence

- Use the agreed route snapshot, waypoint index, source IDs and clock/frame.
- Require both horizontal and altitude proximity.
- Require current monitoring and telemetry, with no pending intervention.
- Require multiple distinct position receipts over an explicit dwell period.
- Rechecking one cached position must not count as multiple samples.
- Dwell duration, sample count and maximum sample gap must be explicit inputs.
- Sampled proximity does not prove uninterrupted physical stability.
- Missing, stale, invalid or out-of-tolerance samples invalidate accumulated
  evidence; reacquisition requires a new qualifying sequence.
- A deadline expiry cannot be reported as arrival.

No numerical thresholds are selected by this proposal.

## Proposed progression boundary

A qualifying sequence may produce advisory evidence for the current target.
The execution owner must revalidate current context before changing the index.
Route changes invalidate evidence associated with the previous route.

The last waypoint's proximity does not complete the mission.
Mission completion requires a separately agreed physical end state.

Cancellation, shutdown, recovery or pending intervention blocks progression.
Hold, abort, retry and recovery actions remain outside this proposal.

## Acceptance scenarios

1. At A, proximity to B remains false.
2. A single close sample cannot establish dwell evidence.
3. Repeated checks of the same receipt cannot establish dwell evidence.
4. Stale data, excessive sample gaps or leaving tolerance resets evidence.
5. Route mutation and wrong-source data cannot advance a target.
6. Cancellation and deadline expiry block progression.
7. Reaching the final target cannot independently mark the mission completed.

Active commands and end-to-end SITL execution require a separate
implementation and review.
## Passive SITL sequence experiment

Status: implemented for passive software evaluation; not approved for flight.

The initial experiment uses explicit configuration:

| Parameter | Experimental value |
| --- | --- |
| Horizontal tolerance | 2 m |
| Home-relative altitude tolerance | 0.5 m |
| Maximum local receipt age | 1 s |
| Minimum receipt span | 3 s |
| Minimum qualifying local receipts | 7 |
| Maximum gap | 1 s |
| Intended evaluation interval | 0.5 s |
| Arrival deadline | Explicit caller-supplied monotonic deadline |

These values are experimental inputs, not validated physical flight limits.
The evaluator does not schedule calls or supply default thresholds.

`integration/proximity_sequence.py` calls `review_arrival()` using fixed
requirements, route baseline, waypoint index and deadline. It accumulates
qualifying receipts only when their local timestamps strictly increase.

Repeated receipt timestamps do not increase the sample count. Older receipts,
unavailable reviews, out-of-tolerance positions and excessive gaps invalidate
accumulated evidence. Previously counted timestamps remain excluded after a
reset. Clock regression, mission-state changes and deadline expiry close the
sequence session.

A new session is required when requirements, route baseline, selected target,
clock/frame agreement or deadline changes. The caller owns synchronization
and supplies current monitoring information.

`sequence_met` describes sampled local proximity evidence only. It does not
confirm source message uniqueness, source generation age, uninterrupted
physical stability or arrival. `arrival_confirmed`, `execution_enabled` and
`source_age_verified` remain false.

The module performs no transport reads, flight commands, waypoint progression
or mission transitions. It is not connected to active mission execution.

Validation: the local full suite passed with 2546 tests and 127 subtests.
### Run the synthetic demonstration

```bash
python -m simulation.demo_proximity_sequence
```

The deterministic demonstration covers a qualifying sequence, reset after
leaving tolerance, restart after an excessive gap and session closure at
the deadline. It uses synthetic observations without connections or waiting.
### Preserved position source timestamp

`PositionSnapshot` now carries optional `time_boot_ms` metadata.
`DroneController.observe_flight()` preserves this value when present.
It must be a non-boolean integer in the unsigned 32-bit range.

Missing source timestamps remain `None` for compatibility. Invalid values
reject the position message through the existing invalid-telemetry path.

The source boot timestamp and local monotonic receipt timestamp belong to
different clock domains. Preserving both does not establish source age,
clock synchronization, message uniqueness or a verified boot epoch.

Duplicate detection, ordering, reboot and counter-wrap handling are not
implemented by this change. The proximity sequence still uses local receipt
timestamps; `source_age_verified` remains false.

Validation: the local full suite passed with 2571 tests and 127 subtests.
### Optional source-time progression check

`ProximitySequence` accepts `require_source_time_progress=True`.
The default remains false, preserving local-receipt-only behavior.

When enabled, qualifying samples must have strictly increasing local
receipt timestamps and strictly increasing `time_boot_ms` values.

For a new local receipt:
- Missing source time clears accumulated evidence.
- Repeated source time clears evidence without counting a sample.
- Decreasing source time closes the session.
- Increasing source time permits counting only if all other checks pass.

Counted source-time history survives evidence resets. A decrease is not
classified as a reboot, counter wrap or message reordering; a new session
requires caller-controlled context review.

The check applies to qualifying reviewed samples, not every incoming
telemetry message. It does not synchronize clocks, establish source age
or prove message uniqueness. `source_age_verified` remains false.

Validation: the local full suite passed with 2581 tests and 127 subtests.
### Monitoring integration validation

Synthetic system tests pass position source timestamps through
MissionCoordinator monitoring and FlightSupervisor into ProximitySequence.

The tests cover increasing, repeated and decreasing source timestamps.
Increasing timestamps permit a qualifying sequence; repeated timestamps
reset evidence; decreasing timestamps close the session.

The seven-sample case uses one-second monitoring intervals and spans six
seconds, satisfying the experimental minimum dwell of three seconds.

The mission remains READY, route values remain unchanged and the mocked
source receives only observation calls. No transport or flight commands
are performed.

This validates passive software integration with synthetic telemetry.
It is not live SITL sequence validation or active mission execution.

Validation: the local full suite passed with 2584 tests and 127 subtests.
### Separate collection window and total monitoring budget

`MonitoringConfig` accepts an optional `collection_window`.
When supplied, it must be finite, positive and strictly less than
`observation_timeout`.

The collection window is passed to the supervisor's observation call.
`observation_timeout` remains the total elapsed-time budget, including
collection and evaluation. Exceeding it still produces a monitoring timeout.

Omitting `collection_window` preserves the legacy timeout argument.
Freshness requirements continue to use the total monitoring budget.

Deterministic tests cover configuration validation, legacy compatibility,
evaluation within the reserved budget and rejection of total-budget overruns.
Live SITL timing with the new configuration has not yet been validated.

Validation: the local full suite passed with 2598 tests and 127 subtests.