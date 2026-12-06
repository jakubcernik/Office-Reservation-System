"""Time-driven state changes, run by ``manage.py run_scheduled_jobs`` (BR-06, BR-10, BR-11)."""

import logging

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from ..models import Reservation, Resource
from .lifecycle import CHECK_IN_DEADLINE, notify_after_commit

logger = logging.getLogger(__name__)


@transaction.atomic
def expire_stale_approvals() -> int:
    """Close requests and drafts whose day ended without a decision (BR-06).

    Only requests are announced; a draft was never shown to its owner as a booking.
    """
    stale = Reservation.objects.select_for_update(of=("self",)).filter(reservation_date__lt=timezone.localdate())
    stale.filter(status=Reservation.Status.DRAFT).update(
        status=Reservation.Status.EXPIRED, updated_at=timezone.now()
    )
    return _close(stale.filter(status=Reservation.Status.PENDING_APPROVAL), Reservation.Status.EXPIRED, "expired")


@transaction.atomic
def release_no_shows() -> int:
    """Release desks nobody checked in to by the deadline, with the owner's parking (BR-10)."""
    now = timezone.localtime()
    overdue = Q(reservation_date__lt=now.date())
    if now.time() >= CHECK_IN_DEADLINE:
        overdue |= Q(reservation_date=now.date())

    confirmed = Reservation.objects.select_for_update(of=("self",)).filter(status=Reservation.Status.CONFIRMED)
    released = []
    for desk in confirmed.filter(overdue, resource_type=Resource.ResourceType.DESK, checked_in_at__isnull=True):
        released.append(desk)
        released += confirmed.filter(
            resource_type=Resource.ResourceType.PARKING_SPOT,
            user_id=desk.user_id,
            reservation_date=desk.reservation_date,
        )
    return _close(released, Reservation.Status.NO_SHOW, "released (no check-in)")


def complete_past_reservations() -> int:
    """Close used reservations once their day is over (BR-11). Run after ``release_no_shows``."""
    return (
        Reservation.objects.filter(status=Reservation.Status.CONFIRMED, reservation_date__lt=timezone.localdate())
        .exclude(resource_type=Resource.ResourceType.DESK, checked_in_at__isnull=True)
        .update(status=Reservation.Status.COMPLETED, updated_at=timezone.now())
    )


def _close(reservations, status, action: str) -> int:
    count = 0
    for reservation in reservations:
        reservation.status = status
        reservation.save(update_fields=["status", "updated_at"])
        notify_after_commit(action, reservation)
        count += 1
    if count:
        logger.info("%s: %s reservation(s).", action, count)
    return count
