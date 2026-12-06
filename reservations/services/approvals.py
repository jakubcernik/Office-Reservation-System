from django.db import transaction
from django.db.models import QuerySet
from django.utils import timezone

from ..models import Reservation
from .errors import ReservationError
from .lifecycle import allocate, lock_for_allocation, notify_after_commit
from .permissions import user_can_approve
from .rules import ensure_can_allocate


def pending_approval_requests() -> QuerySet[Reservation]:
    """Requests waiting for a decision, oldest reservation day first.

    Requests whose day is over are left out even before the scheduled job
    marks them EXPIRED (BR-06).
    """
    return (
        Reservation.objects.select_related("resource", "user")
        .filter(status=Reservation.Status.PENDING_APPROVAL, reservation_date__gte=timezone.localdate())
        .order_by("reservation_date", "resource__name")
    )


@transaction.atomic
def decide_approval(reservation: Reservation, *, actor, approve: bool) -> Reservation:
    """Office manager decides about a request waiting for approval (OP-05).

    Approving allocates the resource, so the rules are checked again: the world
    may have changed since the request was created (BR-07).
    """
    if not user_can_approve(actor):
        raise ReservationError("Only an office manager can decide about approval requests.")

    reservation = lock_for_allocation(reservation)

    if reservation.status != Reservation.Status.PENDING_APPROVAL:
        raise ReservationError("Only a reservation waiting for approval can be decided.")

    # The scheduled job marks such requests EXPIRED; the decision must not
    # depend on whether it already ran (BR-06).
    if reservation.reservation_date < timezone.localdate():
        raise ReservationError("This request has expired.")

    if not approve:
        reservation.status = Reservation.Status.REJECTED
        reservation.save(update_fields=["status", "updated_at"])
        notify_after_commit("rejected", reservation)
        return reservation

    ensure_can_allocate(reservation)
    allocate(reservation)
    notify_after_commit("approved", reservation)
    return reservation
