import logging
from typing import NoReturn

from sitl_config import SITL_CONNECTION_STRING
from pymavlink import mavutil

logger = logging.getLogger(__name__)


# ArduPilot SITL connection settings
CONNECTION_STRING = SITL_CONNECTION_STRING


def connect_to_drone() -> mavutil.mavfile:
    """Open a SITL connection and wait for its first heartbeat."""
    print("Connecting to ArduPilot SITL...")

    connection = mavutil.mavlink_connection(
        CONNECTION_STRING
    )

    # The factory can also return log readers; telemetry needs a live connection.
    if not isinstance(connection, mavutil.mavfile):
        raise TypeError("Expected a live MAVLink connection.")

    if connection.wait_heartbeat(timeout=15) is None:
        raise TimeoutError("No heartbeat received from ArduPilot SITL within 15 seconds.")

    print("Connection established!")
    print(f"System ID: {connection.target_system}")
    print(f"Component ID: {connection.target_component}")

    return connection


def read_telemetry(connection: mavutil.mavfile) -> NoReturn:
    """Continuously print position telemetry from an existing connection."""
    print("Reading drone telemetry...")

    while True:
        message = connection.recv_match(
            type="GLOBAL_POSITION_INT",
            blocking=True,
            timeout=5,
        )

        if message is None:
            print("Waiting for position data...")
            continue

        latitude = message.lat / 1e7
        longitude = message.lon / 1e7
        altitude = message.relative_alt / 1000.0

        print(
            f"Latitude: {latitude:.7f} | "
            f"Longitude: {longitude:.7f} | "
            f"Altitude: {altitude:.2f} m"
        )


def main() -> None:
    """Open a connection and run the telemetry monitor."""
    try:
        connection = connect_to_drone()
        read_telemetry(connection)

    except KeyboardInterrupt:
        print("\nTelemetry monitoring stopped.")

    except Exception:
        logger.exception(
            "Telemetry monitoring failed.", extra={"event": "telemetry_reader_error"}
        )


if __name__ == "__main__":
    main()