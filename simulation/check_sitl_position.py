"""Read and print one position from a running ArduPilot SITL instance.

Wait for a heartbeat before reading position telemetry. Always close
the connection. No flight commands are sent.
"""

import sys

from pymavlink import mavutil

from sitl_config import SITL_CONNECTION_STRING
from telemetry.position_reader import read_position


def main() -> None:
    """Read one SITL position and close the connection afterward."""
    connection = mavutil.mavlink_connection(SITL_CONNECTION_STRING)

    try:
        heartbeat = connection.wait_heartbeat(timeout=15)
        if heartbeat is None:
            raise TimeoutError("No heartbeat received from SITL.")

        connection.target_system = heartbeat.get_srcSystem()
        connection.target_component = heartbeat.get_srcComponent()

        position = read_position(connection, timeout=5.0)
        print("Position type:", type(position).__name__)
        print(f"Latitude: {position.latitude:.7f}")
        print(f"Longitude: {position.longitude:.7f}")
        print(f"Relative altitude: {position.relative_altitude_m:.3f} m")
    finally:
        connection.close()


if __name__ == "__main__":
    try:
        main()
    except TimeoutError as error:
        print(f"SITL position check failed: {error}", file=sys.stderr)
        sys.exit(1)