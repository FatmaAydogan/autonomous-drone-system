"""Check that the position reader can read a position from a running ArduPilot SITL instance.

Open a connection, wait for a heartbeat, then read and print one position.
Close the connection even if an error occurs. No flight commands are sent.
"""
import sys
from pymavlink import mavutil

from telemetry.position_reader import read_position


def main():
    # Listen for telemetry from the local SITL instance.
    connection = mavutil.mavlink_connection("udpin:127.0.0.1:14551")

    try:
        # Wait for the first heartbeat before reading a position.
        heartbeat = connection.wait_heartbeat(timeout=15)
        if heartbeat is None:
            raise TimeoutError("No heartbeat received from SITL.")

        # Use the heartbeat source to filter subsequent position messages.
        connection.target_system = heartbeat.get_srcSystem()
        connection.target_component = heartbeat.get_srcComponent()

        # Read and print a single position using the existing reader.
        position = read_position(connection, timeout=5.0)
        print("Position type:", type(position).__name__)
        print(f"Latitude: {position.latitude:.7f}")
        print(f"Longitude: {position.longitude:.7f}")
        print(f"Relative altitude: {position.relative_altitude_m:.3f} m")
    finally:
        # Close this connection even if waiting or reading fails.
        connection.close()


if __name__ == "__main__":
    try:
        main()
    except TimeoutError as error:
        # Report expected timeouts and signal failure to the shell.
        print(f"SITL position check failed: {error}", file=sys.stderr)
        sys.exit(1)