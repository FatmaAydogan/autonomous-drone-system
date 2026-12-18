from navigation.waypoint import Waypoint, validated_waypoint_values


class Route:
    """Stores flight targets in their planned order."""

    def __init__(self) -> None:
        # Each route starts with an empty list of waypoints.
        self._waypoints: list[Waypoint] = []

    def add_waypoint(self, waypoint: Waypoint) -> None:
        # Only Waypoint objects can be added to the route.
        if not isinstance(waypoint, Waypoint):
            raise TypeError("Route targets must be Waypoint objects.")
        validated_waypoint_values(waypoint)

        # Append the target to preserve the planned order.
        self._waypoints.append(waypoint)

    def get_waypoints(self) -> tuple[Waypoint, ...]:
        # Capture membership, then revalidate the original objects. A saved
        # tuple protects list membership, not future mutation of its targets.
        waypoints = tuple(self._waypoints)
        for waypoint in waypoints:
            validated_waypoint_values(waypoint)
        return waypoints
