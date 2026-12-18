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

## Check position telemetry in SITL

With ArduPilot SITL running and MAVProxy forwarding telemetry to
`127.0.0.1:14551`, run this command from the repository root using a
Python environment that has `pymavlink` installed:

```bash
python3 -m simulation.check_sitl_position
```

If the check succeeds, it prints `Position type: Position` followed by
latitude, longitude, and relative altitude, then exits. This checks that
the application can read one position from SITL. It does not send flight
commands or verify waypoint arrival.
