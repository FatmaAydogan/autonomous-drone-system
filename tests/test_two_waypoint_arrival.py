from navigation.arrival import has_reached_waypoint
from navigation.route import Route
from navigation.waypoint import Waypoint


def test_position_at_first_waypoint_does_not_confirm_second():
    route = Route()
    route.add_waypoint(Waypoint(38.0, 29.0, 10.0))
    route.add_waypoint(Waypoint(38.001, 29.0, 10.0))
    first, second = route.get_waypoints()

    # One position at A must confirm A, but not B.
    assert has_reached_waypoint(38.0, 29.0, 10.0, first, 2.0, 1.0) is True
    assert has_reached_waypoint(38.0, 29.0, 10.0, second, 2.0, 1.0) is False
