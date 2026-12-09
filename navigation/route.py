from navigation.waypoint import Waypoint

class Route:
    """Stores flight targets in their planned order."""

    def __init__(self):
        # Each route starts with an empty list of waypoints.
        self._waypoints = []

    def add_waypoint(self, waypoint):
        # Only Waypoint objects can be added to the route.
        if not isinstance(waypoint, Waypoint):
            raise TypeError("Route targets must be Waypoint objects.")
        
        # Append the target to preserve the planned order.
        self._waypoints.append(waypoint)


    def get_waypoints(self):
        # Return a tuple to prevent changes to the route's list.
        return tuple(self._waypoints)
    
    