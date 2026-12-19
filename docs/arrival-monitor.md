# Waypoint arrival monitoring

`wait_until_waypoint_reached()` checks observed positions for one `Waypoint`.
It uses an existing connection and does not send movement commands or
advance through a route.

- `horizontal_tolerance_m` and `altitude_tolerance_m` are separate limits
  in metres. Both must be satisfied. Current and target altitude must
  use the same home reference.
- `max_age_s` limits the time since the `Position` object was created
  locally. It does not measure the age of the original sensor sample.
- `timeout` is the total waiting budget in seconds.

The monitor returns `True` when one sufficiently recent position is
within both tolerances. If no such position is confirmed in time, it
raises `TimeoutError`. The caller decides how to handle that outcome.

## Shared-runtime integration boundary

This legacy blocking helper requires an exclusively owned connection. Do not pass
MissionCoordinator's shared transport to it: it does not enforce TelemetryOwnership.
Cooperative runtime navigation instead consumes DroneController observations via
FlightSupervisor and the passive navigation adapters. The helper is not imported
by that active runtime path and does not implement a recovery policy.

Numeric conversion overflow, invalid wire ranges, missing fields and nonfinite
clock/deadline values are rejected explicitly. Invalid target mutation is rejected
before reading. Existing supported input types and public parameter defaults are
preserved. A late read still raises TimeoutError. Local object-creation/receipt
freshness cannot establish sensor source age, GPS/EKF quality or home identity.
See the [Step 10.9 report](step10-9-main-reconciliation-report.md).
