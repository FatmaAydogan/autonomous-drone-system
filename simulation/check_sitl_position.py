"""Read bounded SITL position samples and optionally assess proximity.

No flight commands, waypoint progression or mission transitions are sent.
"""

import argparse
import sys
import time

from pymavlink import mavutil

from navigation.arrival import has_reached_waypoint
from navigation.waypoint import Waypoint
from numeric_validation import is_finite_number
from sitl_config import SITL_CONNECTION_STRING
from telemetry.position_reader import read_position


def _positive_number(value: str) -> float:
    number = float(value)
    if not is_finite_number(number) or number <= 0:
        raise argparse.ArgumentTypeError("Value must be finite and positive.")
    return number


def _interval_number(value: str) -> float:
    number = float(value)
    if not is_finite_number(number) or not 0 <= number <= 60:
        raise argparse.ArgumentTypeError(
            "Interval must be between 0 and 60 seconds."
        )
    return number


def main(argv: list[str] | None = None) -> None:
    """Read position samples and always close the connection.

    A direct main() call uses no CLI arguments. The module entry point
    explicitly supplies command-line arguments.
    """
    parser = argparse.ArgumentParser(
        description="Read SITL position without sending flight commands."
    )
    parser.add_argument(
        "--target",
        nargs=3,
        type=float,
        metavar=("LAT", "LON", "ALT"),
        help="Target latitude, longitude and home-relative altitude in metres.",
    )
    parser.add_argument(
        "--horizontal-tolerance-m",
        type=_positive_number,
    )
    parser.add_argument(
        "--altitude-tolerance-m",
        type=_positive_number,
    )
    parser.add_argument(
        "--max-age-s",
        type=_positive_number,
        help="Maximum local position receipt age in seconds.",
    )
    parser.add_argument(
        "--samples",
        type=int,
        default=1,
        help="Number of position samples, from 1 to 100 (default: 1).",
    )
    parser.add_argument(
        "--interval-s",
        type=_interval_number,
        default=0.0,
        help="Wait between successful reads, from 0 to 60 seconds (default: 0).",
    )
    args = parser.parse_args([] if argv is None else argv)

    if not 1 <= args.samples <= 100:
        parser.error("--samples must be between 1 and 100.")
    if args.samples == 1 and args.interval_s != 0:
        parser.error("A nonzero --interval-s requires --samples greater than 1.")

    bounds = (
        args.horizontal_tolerance_m,
        args.altitude_tolerance_m,
        args.max_age_s,
    )
    target = None

    if args.target is not None:
        if any(value is None for value in bounds):
            parser.error(
                "--target requires --horizontal-tolerance-m, "
                "--altitude-tolerance-m and --max-age-s."
            )
        try:
            target = Waypoint(*args.target)
        except (TypeError, ValueError) as error:
            parser.error(str(error))
    elif any(value is not None for value in bounds):
        parser.error("Tolerance and age options require --target.")

    connection = mavutil.mavlink_connection(SITL_CONNECTION_STRING)

    try:
        heartbeat = connection.wait_heartbeat(timeout=15)
        if heartbeat is None:
            raise TimeoutError("No heartbeat received from SITL.")

        connection.target_system = heartbeat.get_srcSystem()
        connection.target_component = heartbeat.get_srcComponent()

        for index in range(args.samples):
            if index > 0 and args.interval_s > 0:
                time.sleep(args.interval_s)

            position = read_position(connection, timeout=5.0)

            if args.samples > 1:
                print(f"Sample {index + 1}/{args.samples}")

            print("Position type:", type(position).__name__)
            print(f"Latitude: {position.latitude:.7f}")
            print(f"Longitude: {position.longitude:.7f}")
            print(f"Relative altitude: {position.relative_altitude_m:.3f} m")

            if target is not None:
                proximity = has_reached_waypoint(
                    latitude=position.latitude,
                    longitude=position.longitude,
                    relative_altitude_m=position.relative_altitude_m,
                    target=target,
                    horizontal_tolerance_m=args.horizontal_tolerance_m,
                    altitude_tolerance_m=args.altitude_tolerance_m,
                )

                # Check local receipt age after computing proximity.
                if position.is_fresh(args.max_age_s):
                    print(f"Target proximity: {proximity}")
                else:
                    print("Target proximity: unavailable (stale position)")

                print("Proximity is not confirmed arrival or flight permission.")

        if args.samples > 1:
            print(
                "Local receipt age only; "
                "source generation age is unverified."
            )
    finally:
        connection.close()


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (TimeoutError, OSError, ValueError) as error:
        print(f"SITL position check failed: {error}", file=sys.stderr)
        sys.exit(1)