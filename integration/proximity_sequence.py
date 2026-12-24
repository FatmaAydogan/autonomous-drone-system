"""Accumulate passive proximity evidence from reviewed local receipts.

Each update calls review_arrival() with fixed session requirements.
The caller supplies current monitoring and declared clock/frame context.
This module performs no I/O.

Optional source-time progression rejects missing, repeated or decreasing
boot timestamps in qualifying samples. It does not establish source age,
message uniqueness, physical stability or permission to fly.
"""

from dataclasses import dataclass

from autonomy.mission_coordinator import MonitoringStatus
from autonomy.mission_manager import MissionState
from integration.navigation_review import (
    ArrivalAssessment,
    ArrivalReviewRequirements,
    RouteSnapshot,
    review_arrival,
)
from landing_interfaces.exchange import ClockDomain, ReferenceFrame
from navigation.route import Route
from numeric_validation import is_finite_number


@dataclass(frozen=True)
class ProximitySequencePolicy:
    dwell_s: float
    minimum_samples: int
    maximum_gap_s: float

    def __post_init__(self) -> None:
        for name in ("dwell_s", "maximum_gap_s"):
            value = getattr(self, name)
            if not is_finite_number(value) or value <= 0:
                raise ValueError(f"{name} must be finite and positive.")

        if (
            isinstance(self.minimum_samples, bool)
            or not isinstance(self.minimum_samples, int)
            or self.minimum_samples < 2
        ):
            raise ValueError(
                "minimum_samples must be an integer of at least 2."
            )


@dataclass(frozen=True)
class ProximitySequenceEvidence:
    sample_count: int
    receipt_span_s: float
    sequence_met: bool
    reason: str

    @property
    def arrival_confirmed(self) -> bool:
        return False

    @property
    def execution_enabled(self) -> bool:
        return False

    @property
    def source_age_verified(self) -> bool:
        return False


class ProximitySequence:
    """Track one explicit route, target, policy and deadline.

    Use a new instance when requirements, route baseline, selected waypoint,
    clock/frame agreement or deadline changes. Calls must be serialized by
    the owner. Returned evidence is a snapshot, not a reusable flight permit.

    When source-time progression is required, decreasing boot timestamps
    close the session without inferring reboot, wrap or message reordering.
    """

    def __init__(
        self,
        *,
        requirements: ArrivalReviewRequirements,
        policy: ProximitySequencePolicy,
        route: RouteSnapshot,
        waypoint_index: int,
        deadline: float,
        require_source_time_progress: bool = False,
    ) -> None:
        if not isinstance(requirements, ArrivalReviewRequirements):
            raise TypeError("ArrivalReviewRequirements is required.")
        if not isinstance(policy, ProximitySequencePolicy):
            raise TypeError("ProximitySequencePolicy is required.")
        if not isinstance(route, RouteSnapshot):
            raise TypeError("RouteSnapshot is required.")
        if (
            isinstance(waypoint_index, bool)
            or not isinstance(waypoint_index, int)
            or not 0 <= waypoint_index < len(route.values)
        ):
            raise ValueError(
                "Waypoint index must select an existing target."
            )
        if not is_finite_number(deadline) or deadline < 0:
            raise ValueError(
                "Deadline must be finite and nonnegative."
            )
        if not isinstance(require_source_time_progress, bool):
            raise TypeError(
                "require_source_time_progress must be boolean."
            )

        self._requirements = requirements
        self._policy = policy
        self._route = route
        self._waypoint_index = waypoint_index
        self._deadline = deadline
        self._require_source_time_progress = require_source_time_progress

        self._first_receipt: float | None = None
        self._last_receipt: float | None = None
        self._highest_receipt: float | None = None
        self._highest_source_time: int | None = None
        self._last_checked_at: float | None = None
        self._mission_state: MissionState | None = None
        self._sample_count = 0
        self._closed = False

    def _clear(self) -> None:
        """Clear evidence while retaining counted receipt/source history."""
        self._first_receipt = None
        self._last_receipt = None
        self._sample_count = 0

    def _evidence(self, reason: str) -> ProximitySequenceEvidence:
        span = 0.0
        if (
            self._first_receipt is not None
            and self._last_receipt is not None
        ):
            span = self._last_receipt - self._first_receipt

        met = (
            self._sample_count >= self._policy.minimum_samples
            and span >= self._policy.dwell_s
        )
        return ProximitySequenceEvidence(
            sample_count=self._sample_count,
            receipt_span_s=span,
            sequence_met=met,
            reason=reason,
        )

    def _consume(
        self,
        assessment: ArrivalAssessment,
    ) -> ProximitySequenceEvidence:
        """Consume a review result produced within this session."""
        if not isinstance(assessment, ArrivalAssessment):
            raise TypeError("ArrivalAssessment is required.")

        now = assessment.checked_at
        if not is_finite_number(now) or now < 0:
            self._clear()
            raise ValueError(
                "Assessment time must be finite and nonnegative."
            )

        if (
            self._last_checked_at is not None
            and now < self._last_checked_at
        ):
            self._clear()
            self._closed = True
            return self._evidence("CLOCK_MOVED_BACKWARD")

        self._last_checked_at = now

        if self._closed:
            self._clear()
            return self._evidence("SESSION_CLOSED")

        if now >= self._deadline or assessment.timed_out:
            self._clear()
            self._closed = True
            return self._evidence("TIMED_OUT")

        if (
            assessment.route != self._route
            or assessment.waypoint_index != self._waypoint_index
        ):
            self._clear()
            return self._evidence("TARGET_CONTEXT_MISMATCH")

        if (
            "ARRIVAL_DEADLINE_UNSPECIFIED"
            in assessment.uncertainties
        ):
            self._clear()
            return self._evidence("REVIEW_DEADLINE_UNSPECIFIED")

        if self._mission_state is None:
            self._mission_state = assessment.mission_state
        elif assessment.mission_state != self._mission_state:
            self._clear()
            self._closed = True
            return self._evidence("MISSION_CONTEXT_CHANGED")

        if (
            not assessment.available
            or assessment.proximity_met is not True
        ):
            self._clear()
            return self._evidence("REVIEW_NOT_QUALIFYING")

        position = assessment.position
        assert position is not None
        receipt = position.received_at

        if (
            (position.system_id, position.component_id)
            != (
                self._requirements.expected_system,
                self._requirements.expected_component,
            )
            or not (
                0
                <= now - receipt
                <= self._requirements.max_receipt_age_s
            )
        ):
            self._clear()
            return self._evidence("RECEIPT_NOT_QUALIFYING")

        if (
            self._last_receipt is not None
            and now - self._last_receipt
            > self._policy.maximum_gap_s
        ):
            self._clear()

        if self._highest_receipt is not None:
            if receipt < self._highest_receipt:
                self._clear()
                return self._evidence("OUT_OF_ORDER_RECEIPT")
            if receipt == self._highest_receipt:
                return self._evidence("NO_NEW_LOCAL_RECEIPT")

        if (
            self._last_receipt is not None
            and receipt - self._last_receipt
            > self._policy.maximum_gap_s
        ):
            self._clear()

        if self._require_source_time_progress:
            source_time = position.time_boot_ms

            if source_time is None:
                self._clear()
                return self._evidence("SOURCE_TIME_UNAVAILABLE")

            if (
                isinstance(source_time, bool)
                or not isinstance(source_time, int)
                or not 0 <= source_time <= 2**32 - 1
            ):
                self._clear()
                self._closed = True
                return self._evidence("SOURCE_TIME_INVALID")

            if self._highest_source_time is not None:
                if source_time < self._highest_source_time:
                    self._clear()
                    self._closed = True
                    return self._evidence("SOURCE_TIME_REGRESSED")

                if source_time == self._highest_source_time:
                    self._clear()
                    return self._evidence("SOURCE_TIME_NOT_ADVANCING")

            self._highest_source_time = source_time

        self._highest_receipt = receipt
        if self._first_receipt is None:
            self._first_receipt = receipt
        self._last_receipt = receipt
        self._sample_count += 1

        evidence = self._evidence("COLLECTING")
        if evidence.sequence_met:
            return self._evidence("LOCAL_PROXIMITY_SEQUENCE_MET")
        return evidence

    def update(
        self,
        *,
        mission_state: MissionState,
        monitoring: MonitoringStatus,
        route: Route | None,
        now: float,
        declared_clock: ClockDomain | None,
        declared_frame: ReferenceFrame | None,
        recovery_in_progress: bool,
    ) -> ProximitySequenceEvidence:
        """Review current context using this session's fixed requirements."""
        try:
            assessment = review_arrival(
                self._requirements,
                mission_state=mission_state,
                monitoring=monitoring,
                route=route,
                expected_route=self._route,
                waypoint_index=self._waypoint_index,
                now=now,
                declared_clock=declared_clock,
                declared_frame=declared_frame,
                deadline=self._deadline,
                recovery_in_progress=recovery_in_progress,
            )
        except (TypeError, ValueError):
            self._clear()
            self._closed = True
            raise

        return self._consume(assessment)