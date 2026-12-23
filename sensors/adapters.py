"""Pure adapters over existing validated formats; never read a transport."""

from sensors.contracts import (
    SensorIdentity,
    SensorMeasurement,
    SensorObservation,
    SensorStatus,
)
from telemetry.flight_observation import PositionSnapshot


def position_snapshot_to_sensor(
    snapshot: PositionSnapshot, *, sensor_id: str
) -> SensorObservation:
    """Preserve GLOBAL_POSITION_INT units, source identity and local receipt time.

    sensor_type names the existing message format, not a discovered GPS device.
    No source measurement time or unique message ID exists in PositionSnapshot.
    Availability must be evaluated separately; conversion is not a health check.
    """
    if not isinstance(snapshot, PositionSnapshot):
        raise TypeError("Expected a validated PositionSnapshot.")
    # Capture fields once and reuse the existing immutable contract's validation.
    value = PositionSnapshot(
        snapshot.latitude,
        snapshot.longitude,
        snapshot.relative_altitude_m,
        snapshot.system_id,
        snapshot.component_id,
        snapshot.received_at,
    )
    return SensorObservation(
        identity=SensorIdentity(
            sensor_id,
            "GLOBAL_POSITION_INT",
            f"mavlink:{value.system_id}:{value.component_id}",
        ),
        received_at=value.received_at,
        status=SensorStatus.AVAILABLE,
        measurements=(
            SensorMeasurement("latitude", value.latitude, "deg"),
            SensorMeasurement("longitude", value.longitude, "deg"),
            SensorMeasurement("relative_altitude_home", value.relative_altitude_m, "m"),
        ),
    )
