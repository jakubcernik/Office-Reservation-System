"""Service layer — the only owner of Reservation lifecycle changes.

Every change of ``Reservation.status`` lives in this package (RULE-1, ADR-01 in
``docs/architecture.md``). Controllers import from here, not from the modules.
"""

from ..integrations.notifications import retry_failed_notifications
from .approvals import decide_approval, pending_approval_requests
from .availability import active_resources, available_resources_for_date, current_user_reservations
from .errors import ReservationError
from .expiry import complete_past_reservations, expire_stale_approvals, release_no_shows
from .floor_plan import VIEWBOX, floor_plan_spots
from .lifecycle import (
    CANCELLABLE_STATUSES,
    CHECK_IN_DEADLINE,
    cancel_reservation,
    check_in,
    confirm_reservation,
    create_draft,
    create_reservation,
)
from .permissions import MANAGER_GROUP_NAME, user_can_approve
from .rules import ensure_can_allocate, user_has_confirmed_desk

__all__ = [
    "CANCELLABLE_STATUSES",
    "CHECK_IN_DEADLINE",
    "MANAGER_GROUP_NAME",
    "VIEWBOX",
    "ReservationError",
    "active_resources",
    "available_resources_for_date",
    "cancel_reservation",
    "check_in",
    "complete_past_reservations",
    "confirm_reservation",
    "create_draft",
    "create_reservation",
    "current_user_reservations",
    "decide_approval",
    "ensure_can_allocate",
    "expire_stale_approvals",
    "floor_plan_spots",
    "pending_approval_requests",
    "release_no_shows",
    "retry_failed_notifications",
    "user_can_approve",
    "user_has_confirmed_desk",
]
