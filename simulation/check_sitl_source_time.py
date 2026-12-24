"""Inspect position source timestamps from an exclusively owned SITL stream.

No flight commands or stream requests are sent. Source boot time is not
synchronized with the local monotonic clock.
"""

import sys

from pymavlink import mavutil

from autonomy.drone_controller import DroneController
from sitl_config import SITL_CONNECTION_STRING


def main() -> int:
    """Inspect three bounded observation windows and close the connection."""
    connection = mavutil.mavlink_connection(SITL_CONNECTION_STRING)
    complete = True
    previous_source_time: int | None = None

    try:
        heartbeat = connection.wait_heartbeat(timeout=15)
        if heartbeat is None:
            raise TimeoutError("No heartbeat received from SITL.")

        connection.target_system = heartbeat.get_srcSystem()
        connection.target_component = heartbeat.get_srcComponent()

        controller = DroneController(
            connection_string=SITL_CONNECTION_STRING
        )
        controller.connection = connection

        print("PASSIVE SITL SOURCE-TIME CHECK")
        print("Each window exposes its final valid position snapshot.")

        for index in range(3):
            observation = controller.observe_flight(timeout=1.0)
            position = observation.position

            print(f"\nWindow {index + 1}/3")
            print(f"Invalid messages: {observation.invalid_messages}")
            print(f"Foreign messages: {observation.foreign_messages}")

            if observation.invalid_messages:
                complete = False

            if position is None:
                print("Position: unavailable")
                complete = False
                continue

            print(
                f"Source: {position.system_id}/"
                f"{position.component_id}"
            )
            print(f"Local receipt: {position.received_at:.6f} s")
            print(f"Source boot time: {position.time_boot_ms} ms")

            source_time = position.time_boot_ms
            if source_time is None:
                print("Source-time comparison: unavailable")
                complete = False
                continue

            if previous_source_time is None:
                print("Source-time comparison: first available timestamp")
            elif source_time > previous_source_time:
                print("Source-time comparison: increased")
            elif source_time == previous_source_time:
                print("Source-time comparison: unchanged")
            else:
                print("Source-time comparison: decreased; cause unknown")

            previous_source_time = source_time

        print("\nSource age and clock synchronization remain unverified.")
        print("Intermediate messages within each window are not displayed.")
        print("No arrival assessment or flight commands are performed.")
        return 0 if complete else 1

    finally:
        connection.close()


if __name__ == "__main__":
    try:
        exit_code = main()
    except (TimeoutError, OSError, ValueError) as error:
        print(f"SITL source-time check failed: {error}", file=sys.stderr)
        exit_code = 1

    sys.exit(exit_code)