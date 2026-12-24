import time
from dataclasses import replace

from pymavlink import mavutil

from numeric_validation import is_finite_number
from telemetry.flight_observation import FlightObservation, PositionSnapshot
from telemetry.ownership import TelemetryOwnership, telemetry_operation

SITL_CONNECTION_STRING = "udpin:127.0.0.1:14551"


def validate_positive_number(value: float, name: str) -> None:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not is_finite_number(value)
        or value <= 0
    ):
        raise ValueError(f"{name} must be a finite positive number.")


def validate_flight_mode_fields(heartbeat: object) -> None:
    base_mode = getattr(heartbeat, "base_mode", None)
    custom_mode = getattr(heartbeat, "custom_mode", None)
    if (
        isinstance(base_mode, bool)
        or not isinstance(base_mode, int)
        or not 0 <= base_mode <= 255
        or isinstance(custom_mode, bool)
        or not isinstance(custom_mode, int)
        or not 0 <= custom_mode <= 0xFFFFFFFF
    ):
        raise ValueError("Invalid HEARTBEAT flight mode fields.")


#Converting numerical error codes from ArduPilot into human-readable text
def result_name(result):
   
    entry = mavutil.mavlink.enums["MAV_RESULT"].get(result)
    return entry.name if entry is not None else str(result)


class DroneController:

    def __init__(
        self,
        connection_string: str = SITL_CONNECTION_STRING,
        telemetry_freshness: float = 3.0,
        telemetry_access: TelemetryOwnership | None = None,
    ) -> None:
        validate_positive_number(telemetry_freshness, "Telemetry freshness")
        self.connection_string = connection_string
        self.telemetry_freshness = telemetry_freshness
        self.connection: mavutil.mavfile | None = None
        self.telemetry_access = (
            telemetry_access if telemetry_access is not None else TelemetryOwnership()
        )
        self._recovering = False

    @telemetry_operation
    def connect(self):
        print("Connecting to ArduPilot...")

        connection = mavutil.mavlink_connection(
            self.connection_string
        )

        # The factory also supports log readers, which are not live connections.
        if not isinstance(connection, mavutil.mavfile):
            raise TypeError("Expected a live MAVLink connection.")

        heartbeat = connection.wait_heartbeat(timeout=15)

        if heartbeat is None:
            raise TimeoutError("No heartbeat received from drone.")

        connection.target_system = heartbeat.get_srcSystem()
        connection.target_component = heartbeat.get_srcComponent()
        self.connection = connection

        print("Drone connected successfully!")
        print(f"System ID: {connection.target_system}")
        print(f"Component ID: {connection.target_component}")



    @telemetry_operation
    def verify_sitl(self, timeout=10):

        if self.connection is None:
            raise RuntimeError("Drone is not connected.")

        validate_positive_number(timeout, "Timeout")
        print("Checking SITL environment...")

        if self.connection_string != SITL_CONNECTION_STRING:
            raise RuntimeError(
                "Unexpected connection address for SITL test."
            )

        deadline = time.monotonic() + timeout

        while (receive_time := time.monotonic()) < deadline:
            message = self.connection.recv_match(
                type="SIMSTATE",
                blocking=True,
                timeout=min(1.0, deadline - receive_time)
            )

            if message is None:
                continue

            if message.get_srcSystem() != self.connection.target_system:
                continue

            if message.get_srcComponent() != self.connection.target_component:
                continue

            if time.monotonic() >= deadline:
                break
            print("SITL simulation telemetry confirmed.")
            return True

        raise RuntimeError(
            "SIMSTATE not received. SITL could not be verified."
        )


    @telemetry_operation
    def check_preflight_state(self, timeout: float=10.0) -> bool:

        if self.connection is None:
            raise RuntimeError("Drone is not connected.")

        validate_positive_number(timeout, "Timeout")
        print("Checking preflight state...")
        # Request EXTENDED_SYS_STATE telemetry at 2 Hz.
        self.connection.mav.command_long_send(
            self.connection.target_system,
            self.connection.target_component,
            mavutil.mavlink.MAV_CMD_SET_MESSAGE_INTERVAL,
            0,
            mavutil.mavlink.MAVLINK_MSG_ID_EXTENDED_SYS_STATE,
            500000,
            0, 0, 0, 0, 0,
        )

        deadline = time.monotonic() + timeout

        ground_time = None
        disarmed_time = None

        while (receive_time := time.monotonic()) < deadline:
            message = self.connection.recv_match(
                type=["EXTENDED_SYS_STATE", "HEARTBEAT"],
                blocking=True,
                timeout=min(1.0, deadline - receive_time)
            )

            if message is None:
                continue

            if message.get_srcSystem() != self.connection.target_system:
                continue

            if message.get_srcComponent() != self.connection.target_component:
                continue

            now = time.monotonic()
            if now >= deadline:
                break

            if message.get_type() == "EXTENDED_SYS_STATE":
                landed_state = getattr(message, "landed_state", None)
                if isinstance(landed_state, bool) or not isinstance(landed_state, int):
                    ground_time = None
                    continue
                if landed_state == (
                    mavutil.mavlink.MAV_LANDED_STATE_ON_GROUND
                ):
                    ground_time = now
                else:
                    ground_time = None

            elif message.get_type() == "HEARTBEAT":
                base_mode = getattr(message, "base_mode", None)
                if (
                    isinstance(base_mode, bool)
                    or not isinstance(base_mode, int)
                    or not 0 <= base_mode <= 255
                ):
                    disarmed_time = None
                    continue
                armed = bool(
                    base_mode
                    & mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED
                )

                if not armed:
                    disarmed_time = now
                else:
                    disarmed_time = None

            ground_recent = (
                ground_time is not None
                and now - ground_time <= self.telemetry_freshness
            )

            disarmed_recent = (
                disarmed_time is not None
                and now - disarmed_time <= self.telemetry_freshness
            )

            if ground_recent and disarmed_recent:
                print("Preflight state confirmed!")
                print("Drone is ON_GROUND and DISARMED.")
                return True

        raise TimeoutError(
            "Preflight state could not be confirmed."
        )




    @telemetry_operation
    def get_flight_mode(self, timeout: float = 5.0) -> str:
        if self.connection is None:
            raise RuntimeError("Drone is not connected.")

        if (
            isinstance(timeout, bool)
            or not isinstance(timeout, (int, float))
            or not is_finite_number(timeout)
            or timeout <= 0
        ):
            raise ValueError("Timeout must be a finite positive number.")

        deadline = time.monotonic() + timeout

        while (receive_time := time.monotonic()) < deadline:
            heartbeat = self.connection.recv_match(
                type="HEARTBEAT",
                blocking=True,
                timeout=min(1.0, deadline - receive_time)
            )

            if heartbeat is None:
                continue

            if heartbeat.get_srcSystem() != self.connection.target_system:
                continue

            if heartbeat.get_srcComponent() != self.connection.target_component:
                continue

            if time.monotonic() >= deadline:
                break

            validate_flight_mode_fields(heartbeat)

            mode = mavutil.mode_string_v10(heartbeat)
            if not isinstance(mode, str) or not mode or mode.startswith("Mode("):
                raise ValueError("Unknown HEARTBEAT flight mode.")
            return mode

        raise TimeoutError("No heartbeat received.")



#read the arm status from the drone itself
    @telemetry_operation
    def is_armed(self, timeout: float =5.0) ->bool:
        
        if self.connection is None:
            raise RuntimeError("Drone is not connected.")

        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not is_finite_number(timeout):
            raise ValueError("Timeout must be a finite positive number.")

        if timeout <= 0:
            raise ValueError("Timeout must be greater than zero.")

        deadline = time.monotonic() + timeout

        while True:
            remaining_time = deadline - time.monotonic()

            if remaining_time <= 0:
                break

            heartbeat = self.connection.recv_match(
            type="HEARTBEAT",
            blocking=True,
            timeout=min(1.0, remaining_time),)

            if heartbeat is None:
                continue

            if heartbeat.get_srcSystem() != self.connection.target_system:
                continue

            if heartbeat.get_srcComponent() != self.connection.target_component:
                continue

            if time.monotonic() >= deadline:
                break

            base_mode = getattr(heartbeat, "base_mode", None)

            if (isinstance(base_mode, bool) or not isinstance(base_mode, int) or not 0 <= base_mode <= 255):
                raise ValueError("Invalid HEARTBEAT base_mode.")

            return bool(
            base_mode & mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED)

        raise TimeoutError("No heartbeat received.")
    
    
    @telemetry_operation
    def set_flight_mode(self, mode: str, timeout: float=10.0) -> bool:
        #max 10 sec for mode change confirmation
        if self.connection is None:
            raise RuntimeError("Drone is not connected.")


        if (
            isinstance(timeout, bool)
            or not isinstance(timeout, (int,float))
            or not is_finite_number(timeout) or timeout <= 0
        ):
            raise ValueError("Timeout must be a finite positive number.")

        mode = mode.upper()
        #the ID of the relevant mode for MAVLink 
        mode_mapping = self.connection.mode_mapping()


        if mode_mapping is None:
            raise RuntimeError(
                "Flight modes are unavailable: vehicle type is unknown or unsupported."
            )

        if mode not in mode_mapping:
            raise ValueError(f"Unsupported flight mode: {mode}")

        mode_id = mode_mapping[mode]

        self.connection.mav.set_mode_send(
            self.connection.target_system,
            mavutil.mavlink.MAV_MODE_FLAG_CUSTOM_MODE_ENABLED,
            mode_id
        )

        print(f"Flight mode change requested: {mode}")

        deadline = time.monotonic() + timeout

        while True:
            remaining_time = deadline - time.monotonic()

            if remaining_time <= 0:
                break

            heartbeat = self.connection.recv_match(
            type="HEARTBEAT",
            blocking=True,
            timeout=min(1.0, remaining_time),)

            if heartbeat is None:
                    continue

            if heartbeat.get_srcSystem() != self.connection.target_system:
                    continue

            if heartbeat.get_srcComponent() != self.connection.target_component:
                    continue

            if time.monotonic() >= deadline:
                break
            validate_flight_mode_fields(heartbeat)
            current_mode = mavutil.mode_string_v10(heartbeat)

            if current_mode == mode:
                    print(f"Flight mode confirmed: {current_mode}")
                    return True

        raise TimeoutError(
            f"Flight mode change to {mode} was not confirmed."
        )


#activates the engines
    @telemetry_operation
    def arm(self, timeout: float = 15.0) -> bool:

        if self.connection is None:
            raise RuntimeError("Drone is not connected.")

        validate_positive_number(timeout, "Timeout")
        print("Requesting drone arming...")

        self.connection.mav.command_long_send(

            self.connection.target_system,# ID of the Drone
            self.connection.target_component,# ID of the MAVLink 
            mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM,#ID of the arm/diasrm
            0,  #0 = disarm
            1,  # 1 = Arm
            0, 0, 0, 0, 0, 0
        )

        deadline = time.monotonic() + timeout

        #to find teh reason if it is rejected
        last_status_text = None 


        #control heartbeat messages
        while (receive_time := time.monotonic()) < deadline:
            message = self.connection.recv_match(
                type=["COMMAND_ACK", "HEARTBEAT", "STATUSTEXT"],
                blocking=True,
                timeout=min(1.0, deadline - receive_time)
            )

            if message is None:
                continue

            if message.get_srcSystem() != self.connection.target_system:
                continue

            message_type = message.get_type()

            if message_type == "STATUSTEXT":
                print(f"ArduPilot: {message.text}")
                last_status_text = message.text
                continue

            if message.get_srcComponent() != self.connection.target_component:
                continue

            if time.monotonic() >= deadline:
                break

            if message_type == "COMMAND_ACK":

                if message.command != mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM:
                    continue

                if message.result not in (
                    mavutil.mavlink.MAV_RESULT_ACCEPTED,
                    mavutil.mavlink.MAV_RESULT_IN_PROGRESS
                ):
                    raise RuntimeError(
                        f"Arming command rejected. Result: {result_name(message.result)}"
                        f" | Last ArduPilot message: {last_status_text}"
                    )


                print("Arming command acknowledged.")
                continue

            if message_type == "HEARTBEAT":
                base_mode = getattr(message, "base_mode", None)
                if (
                    isinstance(base_mode, bool)
                    or not isinstance(base_mode, int)
                    or not 0 <= base_mode <= 255
                ):
                    raise ValueError("Invalid HEARTBEAT base_mode.")
                armed = bool(
                    base_mode
                    & mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED
                )

                if armed:
                    print("Drone arming confirmed!")
                    return True

        raise TimeoutError(
            "Drone arming was not confirmed within the timeout."
        )


#turn off the engines
    @telemetry_operation
    def disarm(self, timeout: float = 15.0) -> bool:

        if self.connection is None:
            raise RuntimeError("Drone is not connected.")

        validate_positive_number(timeout, "Timeout")
        print("Requesting drone disarming...")

        self.connection.mav.command_long_send(
            self.connection.target_system,
            self.connection.target_component,
            mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM,
            0,
            0,  # 0 = Disarm
            0, 0, 0, 0, 0, 0
        )

        deadline = time.monotonic() + timeout

        while (receive_time := time.monotonic()) < deadline:
            message = self.connection.recv_match(
                type=["HEARTBEAT", "COMMAND_ACK"],
                blocking=True,
                timeout=min(1.0, deadline - receive_time)
            )

            if message is None:
                continue

            if message.get_srcSystem() != self.connection.target_system:
                continue

            if message.get_srcComponent() != self.connection.target_component:
                continue


            if time.monotonic() >= deadline:
                break

            if message.get_type() == "COMMAND_ACK":
                if message.command != mavutil.mavlink.MAV_CMD_COMPONENT_ARM_DISARM:
                    continue

                if message.result not in (
                    mavutil.mavlink.MAV_RESULT_ACCEPTED,
                    mavutil.mavlink.MAV_RESULT_IN_PROGRESS
                ):
                    raise RuntimeError(
                        f"Disarming rejected: {message.result}"
                    )

            elif message.get_type() == "HEARTBEAT":
                base_mode = getattr(message, "base_mode", None)
                if (
                    isinstance(base_mode, bool)
                    or not isinstance(base_mode, int)
                    or not 0 <= base_mode <= 255
                ):
                    raise ValueError("Invalid HEARTBEAT base_mode.")
                armed = bool(
                    base_mode
                    & mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED
                )

                if not armed:
                    print("Drone disarming confirmed!")
                    return True

        raise TimeoutError("Drone disarming was not confirmed.")


    
    @telemetry_operation
    def takeoff(self, altitude: float, timeout: float = 10.0) -> bool:

        if self.connection is None:
            raise RuntimeError("Drone is not connected.")

        validate_positive_number(altitude, "Takeoff altitude")
        validate_positive_number(timeout, "Timeout")

        print(f"Requesting takeoff to {altitude} meters...")

        self.connection.mav.command_long_send(
            self.connection.target_system,
            self.connection.target_component,
            mavutil.mavlink.MAV_CMD_NAV_TAKEOFF,
            0,
            0, 0, 0, 0, 0, 0,
            altitude
        )

        deadline = time.monotonic() + timeout

        while (receive_time := time.monotonic()) < deadline:
            message = self.connection.recv_match(
                type=["COMMAND_ACK", "STATUSTEXT"],
                blocking=True,
                timeout=min(1.0, deadline - receive_time)
            )

            if message is None:
                continue

            if message.get_srcSystem() != self.connection.target_system:
                continue

            if message.get_type() == "STATUSTEXT":
                print(f"ArduPilot: {message.text}")
                continue

            if message.get_srcComponent() != self.connection.target_component:
                continue

            if time.monotonic() >= deadline:
                break

            if message.command != mavutil.mavlink.MAV_CMD_NAV_TAKEOFF:
                continue

            result = getattr(message, "result", None)
            if isinstance(result, bool) or not isinstance(result, int) or not 0 <= result <= 255:
                raise ValueError("Invalid TAKEOFF acknowledgment result.")

            if result == mavutil.mavlink.MAV_RESULT_ACCEPTED:
                print("Takeoff command accepted!")
                return True

            if result == mavutil.mavlink.MAV_RESULT_IN_PROGRESS:
                print("Takeoff command in progress...")
                continue

            raise RuntimeError(
                f"Takeoff command rejected. Result: {message.result}"
            )

        raise TimeoutError(
            "Takeoff command acknowledgment not received."
        )




    @telemetry_operation
    def wait_until_altitude(
        self, target_altitude: float, timeout: float = 30.0
    ) -> bool:

        if self.connection is None:
            raise RuntimeError("Drone is not connected.")

        validate_positive_number(target_altitude, "Target altitude")
        if (
            isinstance(timeout, bool)
            or not isinstance(timeout, (int, float))
            or not is_finite_number(timeout)
            or timeout <= 0
        ):
            raise ValueError("Timeout must be a finite positive number.")

        print(f"Waiting to reach {target_altitude} meters...")

        deadline = time.monotonic() + timeout

        #%95 percent success level
        required_altitude = target_altitude * 0.95

        while (receive_time := time.monotonic()) < deadline:
            message = self.connection.recv_match(
                #Global position ınt -> gps ,ımu
                type="GLOBAL_POSITION_INT",
                blocking=True,
                timeout=min(1.0, deadline - receive_time)
            )

            if message is None:
                continue

            if message.get_srcSystem() != self.connection.target_system:
                continue

            if message.get_srcComponent() != self.connection.target_component:
                continue

            raw_altitude = getattr(message, "relative_alt", None)

            if time.monotonic() >= deadline:
                break

            if (
                isinstance(raw_altitude, bool)
                or not isinstance(raw_altitude, int)
                or not -(2**31) <= raw_altitude < 2**31
            ):
                continue

            relative_altitude = raw_altitude / 1000.0

            print(f"Current altitude: {relative_altitude:.2f} m")

            if relative_altitude >= required_altitude:
                print("Target altitude reached!")
                return True

        raise TimeoutError(
            f"Drone did not reach {target_altitude} meters."
        )


    #controlled landing
    #if return true ıt means drone goes to land mode
    @telemetry_operation
    def land(self, timeout: float=15.0) ->bool:
        if self.connection is None:
            raise RuntimeError("Drone is not connected.")

        print("Requesting automatic landing...")

        land_mode_confirmed = self.set_flight_mode(
            "LAND",
            timeout=timeout,
        )

        if land_mode_confirmed is not True:
            raise RuntimeError(
                "LAND mode verification failed."
            )

        print("LAND mode confirmed.")
        print("ArduPilot is now responsible for landing.")

        return True



    @telemetry_operation
    def wait_until_landed(self, timeout: float=60.0) ->bool:
        if self.connection is None:
            raise RuntimeError("Drone is not connected.")

        if (
            isinstance(timeout, bool)
            or not isinstance(timeout, (int, float))
            or not is_finite_number(timeout)
            or timeout <= 0
        ):
            raise ValueError("Timeout must be a finite positive number.")
        print("Waiting for drone to land...")

        # Request EXTENDED_SYS_STATE at 2 Hz.
        self.connection.mav.command_long_send(
            self.connection.target_system,
            self.connection.target_component,
            mavutil.mavlink.MAV_CMD_SET_MESSAGE_INTERVAL,
            0,
            mavutil.mavlink.MAVLINK_MSG_ID_EXTENDED_SYS_STATE,
            500000,
            0, 0, 0, 0, 0
        )

        #calculates the end of the waiting
        deadline = time.monotonic() + timeout

        freshness_limit = self.telemetry_freshness

        ground_time: float | None = None
        disarmed_time: float | None = None

        while (receive_time := time.monotonic()) < deadline:
            message = self.connection.recv_match(

                #EXTENDED_SYS_STATE -> AIR,LAND,GRAOUND,
                #HEARBEAT ->ARM, DISARM
                type=["EXTENDED_SYS_STATE", "HEARTBEAT"],
                blocking=True,
                timeout=min(1.0, deadline - receive_time)
            )

            if message is None:
                continue

            if message.get_srcSystem() != self.connection.target_system:
                continue

            if message.get_srcComponent() != self.connection.target_component:
                continue

            now = time.monotonic()
            if now >= deadline:
                break

            if message.get_type() == "EXTENDED_SYS_STATE":
                landed_state = getattr(message, "landed_state", None)

                if(
                    isinstance(landed_state, bool)
                    or not isinstance(landed_state, int)
                ):
                    ground_time = None
                    continue
                if landed_state == mavutil.mavlink.MAV_LANDED_STATE_ON_GROUND:
                    ground_time = now
                else:
                    ground_time = None

            elif message.get_type() == "HEARTBEAT":
                base_mode = getattr(message, "base_mode", None)

                if (
                    isinstance(base_mode, bool)
                    or not isinstance(base_mode, int)
                    or not 0 <= base_mode <= 255
                ):
                    disarmed_time = None
                    continue

                armed = bool(
                    base_mode & mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED
                )

                if armed:
                    disarmed_time = None
                else:
                    disarmed_time = now

            ground_recent = (
                ground_time is not None
                and now - ground_time <= freshness_limit
            )

            disarmed_recent = (
                disarmed_time is not None
                and now - disarmed_time <= freshness_limit
            )
            if ground_recent and disarmed_recent:
                print("Landing confirmed!")
                print("Drone is on the ground and disarmed")
                return True

            
        raise TimeoutError(
            "Landing could not be confirmed."
        )

    @telemetry_operation
    def recover_landing(self, timeout: float = 60.0) -> bool:
        if self._recovering:
            raise RuntimeError("Landing recovery is already in progress.")
        self._recovering = True
        try:
            return self._recover_landing(timeout)
        finally:
            self._recovering = False

    def _recover_landing(self, timeout: float) -> bool:
        if self.connection is None:
            raise RuntimeError("Drone is not connected.")

        if (
            isinstance(timeout, bool)
            or not isinstance(timeout, (int, float))
            or not is_finite_number(timeout)
            or timeout <= 0
        ):
            raise ValueError("Timeout must be a finite positive number.")

        print("Checking drone state for landing recovery...")

        armed_state = self.is_armed()
        if armed_state is False:
            raise RuntimeError(
                "Landing state is not confirmed: drone is disarmed."
            )
        if armed_state is not True:
            raise RuntimeError("Landing state is not confirmed: ARM state is unknown.")

        current_mode = self.get_flight_mode()

        if not isinstance(current_mode, str) or not current_mode or current_mode.startswith("Mode("):
            raise RuntimeError("Landing state is not confirmed: flight mode is unknown.")

        # Preserve autonomous recovery already selected by the flight controller.
        if current_mode not in ("LAND", "RTL", "SMART_RTL"):
            print("Requesting recovery landing...")
            if self.land() is not True:
                raise RuntimeError("LAND mode verification failed during recovery.")

        print("Waiting for landing confirmation...")

        landing_confirmed = self.wait_until_landed(timeout=timeout)

        if landing_confirmed is not True:
            raise RuntimeError(
                "Landing recovery was not confirmed."
            )

        print("Landing recovery confirmed.")
        return True

    def observe_flight(self, timeout: float = 1.0) -> FlightObservation:
        """Read a bounded window without sending commands or requesting streams."""
        validate_positive_number(timeout, "Timeout")
        with self.telemetry_access.claim("observer"):
            if self.connection is None:
                raise ConnectionError("Drone is not connected.")
            connection = self.connection
            observation = FlightObservation()
            deadline = time.monotonic() + timeout
            while (now := time.monotonic()) < deadline:
                message = connection.recv_match(
                    type=["HEARTBEAT", "GLOBAL_POSITION_INT", "EXTENDED_SYS_STATE"],
                    blocking=True,
                    timeout=min(1.0, deadline - now),
                )
                received = time.monotonic()
                if received >= deadline:
                    break
                if message is None:
                    continue
                kind = ""
                try:
                    system = message.get_srcSystem()
                    component = message.get_srcComponent()
                    if (
                        isinstance(system, bool)
                        or not isinstance(system, int)
                        or not 1 <= system <= 255
                        or isinstance(component, bool)
                        or not isinstance(component, int)
                        or not 1 <= component <= 255
                    ):
                        raise ValueError("Invalid telemetry source identity.")
                    if (
                        system != connection.target_system
                        or component != connection.target_component
                    ):
                        observation = replace(
                            observation,
                            foreign_messages=observation.foreign_messages + 1,
                        )
                        continue
                    kind = message.get_type()
                    if kind == "HEARTBEAT":
                        validate_flight_mode_fields(message)
                        mode = mavutil.mode_string_v10(message)
                        if (
                            not isinstance(mode, str)
                            or not mode
                            or mode.startswith("Mode(")
                        ):
                            raise ValueError("Unknown HEARTBEAT flight mode.")
                        observation = replace(
                            observation,
                            heartbeat_received_at=received,
                            flight_mode=mode,
                            armed=bool(
                                message.base_mode
                                & mavutil.mavlink.MAV_MODE_FLAG_SAFETY_ARMED
                            ),
                        )
                    elif kind == "GLOBAL_POSITION_INT":
                        altitude = getattr(message, "relative_alt", None)
                        if (
                            isinstance(altitude, bool)
                            or not isinstance(altitude, int)
                            or not -(2**31) <= altitude < 2**31
                        ):
                            raise ValueError("Invalid relative altitude.")
                        latitude = getattr(message, "lat", None)
                        longitude = getattr(message, "lon", None)
                        coordinates: list[int] = []
                        for name, value, limit in (
                            ("latitude", latitude, 900_000_000),
                            ("longitude", longitude, 1_800_000_000),
                        ):
                            if (
                                isinstance(value, bool)
                                or not isinstance(value, int)
                                or not -limit <= value <= limit
                            ):
                                raise ValueError(f"Invalid raw {name}.")
                            coordinates.append(value)
                        latitude, longitude = coordinates
                        position = PositionSnapshot(
                            latitude=latitude / 1e7,
                            longitude=longitude / 1e7,
                            relative_altitude_m=altitude / 1000.0,
                            system_id=system,
                            component_id=component,
                            received_at=received,
                            time_boot_ms=getattr(
                                message, "time_boot_ms", None
                            ),
                        )
                        observation = replace(
                            observation,
                            position_received_at=received,
                            relative_altitude=position.relative_altitude_m,
                            position=position,
                        )
                    elif kind == "EXTENDED_SYS_STATE":
                        landed = getattr(message, "landed_state", None)
                        if (
                            isinstance(landed, bool)
                            or not isinstance(landed, int)
                            or not 0 <= landed <= 4
                        ):
                            raise ValueError("Invalid landed state.")
                        observation = replace(
                            observation,
                            landed_received_at=received,
                            landed_state=landed,
                        )
                    else:
                        raise ValueError("Unexpected telemetry message type.")
                except (AttributeError, TypeError, ValueError):
                    observation = replace(
                        observation, invalid_messages=observation.invalid_messages + 1
                    )
                    if kind == "HEARTBEAT":
                        observation = replace(
                            observation,
                            heartbeat_received_at=None,
                            flight_mode=None,
                            armed=None,
                        )
                    elif kind == "GLOBAL_POSITION_INT":
                        observation = replace(
                            observation,
                            position_received_at=None,
                            relative_altitude=None,
                            position=None,
                        )
                    elif kind == "EXTENDED_SYS_STATE":
                        observation = replace(
                            observation, landed_received_at=None, landed_state=None
                        )
            return observation



def main() -> None:
    drone = DroneController()

    flight_attempted = False
    landing_confirmed = False

    try:
        drone.connect()
        if drone.verify_sitl() is not True:
            raise RuntimeError("SITL environment not confirmed.")
        if drone.check_preflight_state() is not True:
            raise RuntimeError("Preflight state not confirmed.")

        current_mode = drone.get_flight_mode()
        print(f"Current flight mode: {current_mode}")

        confirmation = input(
            "SITL ONLY - Type TAKEOFF to continue: "
        )

        if confirmation != "TAKEOFF":
            print("Flight test cancelled.")
            return

        if drone.set_flight_mode("GUIDED") is not True:
            raise RuntimeError("GUIDED mode verification failed.")

        # Track the attempt before arming because the command may fail
        # after changing the actual drone state.
        flight_attempted = True

        if drone.arm() is not True:
            raise RuntimeError("ARM verification failed.")

        if drone.takeoff(5) is not True:
            raise RuntimeError("TAKEOFF verification failed.")

        altitude_confirmed = drone.wait_until_altitude(
            target_altitude=5,
            timeout=30,
        )
        if altitude_confirmed is not True:
            raise RuntimeError("Altitude verification failed.")

        if drone.get_flight_mode() != "GUIDED":
            raise RuntimeError("GUIDED mode lost after takeoff.")

        print("Takeoff altitude confirmed.")

        if drone.land() is not True:
            raise RuntimeError("LAND mode verification failed.")

        if drone.wait_until_landed(timeout=60.0) is not True:
            raise RuntimeError("Landing was not confirmed.")

        landing_confirmed = True

        print("Autonomous flight test completed!")

    except KeyboardInterrupt:
        print("Flight interrupted by user.")

    # Catch unexpected errors at the flight safety boundary.
    except Exception as flight_error:  # noqa: BLE001
        print(f"Flight error: {flight_error}")

    finally:
        if flight_attempted and not landing_confirmed:
            try:
                print("Attempting flight recovery...")

                recovery_result = drone.recover_landing(
                    timeout=60.0
                )

                if recovery_result is not True:
                    raise RuntimeError(
                        "Flight recovery did not confirm landing."
                    )

                landing_confirmed = True
                print("Flight recovery confirmed.")

            # Recovery errors must not be mistaken for safe landing.
            except Exception as recovery_error:  # noqa: BLE001
                print(
                    f"Flight recovery failed: {recovery_error}"
                )
                print(
                    "Drone state may be unsafe or unknown."
                )
                print(
                    "Manual intervention may be required."
                )

        if landing_confirmed:
            print(
                "Flight sequence ended with confirmed landing."
            )

        elif flight_attempted:
            print(
                "Flight sequence ended without confirmed landing."
            )

        else:
            print(
                "Flight sequence ended without an arming attempt."
            )


if __name__ == "__main__":
    main()
