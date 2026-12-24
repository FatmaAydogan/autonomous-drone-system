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
## Live passive monitoring: missing-heartbeat rejection

A live SITL experiment used:
- Collection window: 0.7 s
- Total observation budget: 0.8 s
- Monitoring interval: 0.9 s
- Expected mode: STABILIZE
- Expected armed state: false
- Required source-time progression: enabled

The first observation window contained no heartbeat. Monitoring reported
HEARTBEAT_MISSING, TELEMETRY_STALE, UNEXPECTED_MODE and ARM_STATE_UNKNOWN,
with MonitoringIssue.OBSERVATION_FAILED.

The missing heartbeat left mode and armed state unknown; this does not
demonstrate an actual mode change or arming event.

The proximity sequence retained zero samples. The experiment stopped
without acknowledging the monitoring issue. Mission state remained READY.
No flight commands, waypoint progression or mission completion occurred.

This validates rejection of incomplete live observations. It does not
validate a successful live proximity sequence. The collection window did
not reliably contain a heartbeat in the observed runs.
## Live monitoring-to-proximity sequence experiment

A separate live SITL experiment used the following explicit settings:

| Parameter | Value |
| --- | --- |
| Expected mode / armed state | STABILIZE / false |
| Collection window | 1.2 s |
| Total observation budget | 1.4 s |
| Monitoring interval | 1.5 s |
| Maximum schedule lateness | 0.1 s |
| Supervisor maximum receipt age | 4 s |
| Maximum report age | 4 s |
| Arrival review maximum receipt age | 2 s |
| Horizontal / altitude tolerance | 2 m / 0.5 m |
| Minimum receipt span | 3 s |
| Minimum qualifying samples | 7 |
| Maximum sample gap | 2 s |
| Experiment deadline | 25 s from sequence construction |
| Source-time progression required | true |

The declared target was latitude -35.3632621, longitude 149.1652375,
with home-relative altitude 0.1 m. This was an assessment input, not a
commanded destination.

Seven consecutive evaluations reported RECEIPT_HEALTHY with no monitoring
issue. Seven qualifying local receipts spanned 8.997 seconds and produced
LOCAL_PROXIMITY_SEQUENCE_MET.

The mission remained READY. No flight commands, waypoint progression or
mission completion occurred.

This run validates the passive monitoring-to-sequence path for this
experiment profile. It does not validate the earlier one-second maximum-gap
profile, uninterrupted physical stability, source age or physical arrival.
Home-reference agreement remained declared rather than independently verified.
