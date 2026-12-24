# SITL position-read validation

## Setup

A local ArduCopter SITL instance was running. MAVProxy forwarded telemetry
to `127.0.0.1:14551`.

The position checker used the shared SITL connection setting.

## Command

Run from the repository root:

```bash
~/.venvs/drone-navigation-review/bin/python \
  -m simulation.check_sitl_position
```

## Observed result

```text
Position type: Position
Latitude: -35.3632621
Longitude: 149.1652375
Relative altitude: -0.002 m
```

The process exited with status `0`.

These coordinates are observations from this run, not fixed test
expectations. Later runs may report different values.

## Interpretation

The checker received a heartbeat, selected its source system and
component, and decoded a position.

The reported altitude is relative to the home reference. The negative
value was preserved without clamping it to zero.

## Validation limits

The checker sends no flight commands.

This run validates position reading from simulated telemetry. It does
not establish GPS quality, source capture age, camera integration,
waypoint execution or physical flight.

Target proximity and automatic route progression were not exercised
in this run.
## Passive target-proximity check

```bash
python3 -m simulation.check_sitl_position \
  --target -35.3632621 149.1652375 5 \
  --horizontal-tolerance-m 2 \
  --altitude-tolerance-m 0.5 \
  --max-age-s 1
```

Observed output included:

```text
Latitude: -35.3632622
Longitude: 149.1652375
Relative altitude: -0.001 m
Target proximity: False
Proximity is not confirmed arrival or flight permission.
```

The process exited with status `0`. The measured altitude was outside
the target's altitude tolerance. A false proximity result is not a
program failure.

Thresholds are explicit demonstration inputs, not operational policy.
No flight commands or waypoint progression were performed.
## Positive passive proximity check

```bash
python3 -m simulation.check_sitl_position \
  --target -35.3632621 149.1652375 0.1 \
  --horizontal-tolerance-m 2 \
  --altitude-tolerance-m 0.5 \
  --max-age-s 1
```

Observed output:

```text
Latitude: -35.3632620
Longitude: 149.1652373
Relative altitude: -0.001 m
Target proximity: True
Proximity is not confirmed arrival or flight permission.
```

The process exited with status `0`. The receipt-current position satisfied
both demonstration tolerances. This is a single-sample proximity result,
not stable arrival, waypoint progression or mission completion.

## Bounded repeated position reads

```bash
python3 -m simulation.check_sitl_position \
  --target -35.3632621 149.1652375 0.1 \
  --horizontal-tolerance-m 2 \
  --altitude-tolerance-m 0.5 \
  --max-age-s 1 \
  --samples 3 \
  --interval-s 1
```

The SITL run completed three reads. Each reported `Target proximity: True`;
the process exited with status `0`.

`--samples` accepts 1 to 100, with a default of 1.
`--interval-s` accepts 0 to 60 seconds and waits between successful reads.
A nonzero interval requires more than one sample. Reading stops on error,
and the connection is closed.

The interval is not a fixed-rate sampling guarantee. Messages may accumulate
in transport buffers. Local receipt age does not establish source generation
age, and repeated proximity results do not confirm stable arrival.
No waypoint progression or flight commands are performed.
## Passive source timestamp inspection

Command:

```bash
python -m simulation.check_sitl_source_time
```

Three observation windows returned position snapshots from source 1/1.
Each reported zero invalid and foreign messages.

| Window | Local receipt time (s) | Source boot time (ms) |
| --- | --- | --- |
| 1 | 2208015.195451 | 145441854 |
| 2 | 2208016.197353 | 145442854 |
| 3 | 2208017.192323 | 145443854 |

The displayed source timestamp increased by 1000 ms between windows.
The process exited with status 0.

Only the final retained position in each observation window is displayed.
This run verifies source timestamp preservation in live SITL telemetry.
It does not establish source age, clock synchronization, ordering of all
intermediate messages, confirmed arrival or physical flight readiness.

The checker sends no flight commands or stream requests.