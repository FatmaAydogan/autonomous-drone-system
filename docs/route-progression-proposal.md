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