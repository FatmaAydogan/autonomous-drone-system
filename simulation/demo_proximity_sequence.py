"""Demonstrate passive proximity sequences using synthetic observations."""

from autonomy.flight_supervisor import SafetyEvent, SafetyReport
from autonomy.mission_coordinator import MonitoringStatus
from autonomy.mission_manager import MissionState
from integration.navigation_review import (
    ArrivalReviewRequirements,
    capture_route,
)
from integration.proximity_sequence import (
    ProximitySequence,
    ProximitySequencePolicy,
)
from landing_interfaces.exchange import ClockDomain, ReferenceFrame
from navigation.route import Route
from navigation.waypoint import Waypoint
from telemetry.flight_observation import FlightObservation, PositionSnapshot


def synthetic_monitoring(
    now: float,
    latitude: float,
) -> MonitoringStatus:
    """Build current synthetic monitoring without reading telemetry."""
    position = PositionSnapshot(
        latitude=latitude,
        longitude=29.0,
        relative_altitude_m=5.0,
        system_id=1,
        component_id=1,
        received_at=now,
    )
    observation = FlightObservation(
        heartbeat_received_at=now,
        flight_mode="GUIDED",
        armed=True,
        position_received_at=now,
        relative_altitude=5.0,
        position=position,
    )
    report = SafetyReport(
        now,
        observation,
        (SafetyEvent.RECEIPT_HEALTHY,),
        False,
    )
    return MonitoringStatus(
        True,
        False,
        now + 0.5,
        report,
        now + 1.0,
        True,
        False,
        None,
        False,
        None,
        None,
        frozenset(),
        frozenset(),
        (),
        None,
    )


def main() -> None:
    """Run deterministic examples using caller-supplied synthetic times."""
    requirements = ArrivalReviewRequirements(
        max_receipt_age_s=1.0,
        max_schedule_lateness_s=0.25,
        horizontal_tolerance_m=2.0,
        altitude_tolerance_m=0.5,
        expected_system=1,
        expected_component=1,
        receipt_clock=ClockDomain("local", "synthetic-demo"),
        frame=ReferenceFrame(
            "global-home",
            "synthetic-agreement",
            "home-A",
            ("lat", "lon", "alt"),
        ),
    )
    route = Route()
    route.add_waypoint(Waypoint(38.0, 29.0, 5.0))

    scenarios = (
        (
            "Qualifying sequence",
            tuple((10.0 + index * 0.5, 38.0) for index in range(7)),
        ),
        (
            "Leaving tolerance resets evidence",
            (
                (10.0, 38.0),
                (10.5, 38.0),
                (11.0, 38.001),
                (11.5, 38.0),
            ),
        ),
        (
            "Excessive gap starts a new sequence",
            (
                (10.0, 38.0),
                (10.5, 38.0),
                (12.0, 38.0),
            ),
        ),
        (
            "Deadline closes the session",
            (
                (10.0, 38.0),
                (30.0, 38.0),
                (30.5, 38.0),
            ),
        ),
    )

    print("SYNTHETIC DEMO — no SITL or physical measurements.")
    print("GUIDED and armed values below are synthetic input labels.")

    for label, samples in scenarios:
        sequence = ProximitySequence(
            requirements=requirements,
            policy=ProximitySequencePolicy(
                dwell_s=3.0,
                minimum_samples=7,
                maximum_gap_s=1.0,
            ),
            route=capture_route(route),
            waypoint_index=0,
            deadline=30.0,
        )

        print(f"\n{label}")
        for now, latitude in samples:
            evidence = sequence.update(
                mission_state=MissionState.READY,
                monitoring=synthetic_monitoring(now, latitude),
                route=route,
                now=now,
                declared_clock=requirements.receipt_clock,
                declared_frame=requirements.frame,
                recovery_in_progress=False,
            )
            print(
                f"t={now:.1f} | samples={evidence.sample_count} "
                f"| span={evidence.receipt_span_s:.1f}s "
                f"| sequence_met={evidence.sequence_met} "
                f"| reason={evidence.reason}"
            )

    print("\nLocal receipt sequence only; source generation age is unverified.")
    print("No confirmed arrival, waypoint progression or flight permission.")
    print("No connection, flight commands or real-time waiting are used.")


if __name__ == "__main__":
    main()