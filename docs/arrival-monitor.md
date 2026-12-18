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

## Check arrival at one waypoint

Pass an existing telemetry connection and the `Waypoint` to check:

```python
from navigation.arrival_monitor import wait_until_waypoint_reached

reached = wait_until_waypoint_reached(
    connection=connection,
    target=waypoint,
    horizontal_tolerance_m=2.0,
    altitude_tolerance_m=1.0,
    max_age_s=2.0,
    timeout=10.0,
)
```

The values above are examples. The function returns `True` if it confirms
arrival before the deadline, or raises `TimeoutError` if it cannot confirm
arrival in time. The caller decides what to do next in either case.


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
