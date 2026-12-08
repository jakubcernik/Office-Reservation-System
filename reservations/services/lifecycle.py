from datetime import time, timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from ..integrations.notifications import notify_reservation_event
from ..models import Reservation, Resource
from .errors import ReservationError
from .rules import ensure_can_allocate

#: Local time by which a desk has to be checked in on its day (BR-10).
CHECK_IN_DEADLINE = time(10, 0)

#: States the owner may still withdraw (BR-03 in the C02 specification).
CANCELLABLE_STATUSES = (
    Reservation.Status.DRAFT,
    Reservation.Status.PENDING_APPROVAL,
    Reservation.Status.CONFIRMED,
)


def create_draft(*, user, resource: Resource, reservation_date) -> Reservation:
    if not resource.is_active:
        raise ReservationError("Selected resource is not active.")
    _ensure_day_is_not_over(reservation_date)
    _ensure_booking_horizon(reservation_date)

    return Reservation.objects.create(
        user=user,
        resource=resource,
        reservation_date=reservation_date,
        status=Reservation.Status.DRAFT,
    )


def create_reservation(*, user, resource: Resource, reservation_date) -> Reservation:
    """Create a reservation and settle its state in one step (v0.3 flow).

    The user asks for the resource once. Creating and confirming happen in the
    same transaction, so the result is `CONFIRMED`, or `PENDING_APPROVAL` when
    the resource requires an approval decision (BR-05). Nothing is left in
    `DRAFT`, and a failed check leaves no reservation behind at all.
    """
    with transaction.atomic():
        reservation = create_draft(user=user, resource=resource, reservation_date=reservation_date)
        return confirm_reservation(reservation, actor=user)


def lock_for_allocation(reservation: Reservation) -> Reservation:
    """Reload the reservation and lock its row, its resource's row and its user's row (C04, Q-1).

    Locking the resource row is the authoritative point for BR-02 under
    concurrency: two allocations of the same resource wait for each other, so
    the second one sees the first one's CONFIRMED in ``ensure_can_allocate``.
    The partial unique index stays as the last guard. The user row does the same
    for BR-08, where the two allocations are of different desks and no index
    can help. Call inside a transaction.
    """
    return (
        Reservation.objects.select_for_update(of=("self", "resource", "user"))
        .select_related("resource", "user")
        .get(pk=reservation.pk)
    )


@transaction.atomic
def confirm_reservation(reservation: Reservation, *, actor) -> Reservation:
    reservation = lock_for_allocation(reservation)

    if reservation.user_id != actor.id:
        raise ReservationError("You can only confirm your own reservation.")

    if reservation.status != Reservation.Status.DRAFT:
        raise ReservationError("Only draft reservations can be confirmed.")
    _ensure_day_is_not_over(reservation.reservation_date)
    _ensure_booking_horizon(reservation.reservation_date)

    ensure_can_allocate(reservation)

    # A resource that needs approval does not get allocated here: confirming it
    # creates a request instead (BR-05). Everything else is unchanged.
    if reservation.resource.requires_approval:
        reservation.status = Reservation.Status.PENDING_APPROVAL
        reservation.save(update_fields=["status", "updated_at"])
        notify_after_commit("requested approval", reservation)
        return reservation

    allocate(reservation)
    notify_after_commit("confirmed", reservation)
    return reservation


def allocate(reservation: Reservation) -> None:
    """Store the reservation as CONFIRMED; the DB indexes are the last guard of BR-02 and BR-08.

    Call inside a transaction, after ``ensure_can_allocate`` passed.
    """
    reservation.status = Reservation.Status.CONFIRMED
    now = timezone.localtime()
    if (
        reservation.resource_type == Resource.ResourceType.DESK
        and reservation.reservation_date == now.date()
        and now.time() >= CHECK_IN_DEADLINE
    ):
        # Booking a desk for today after the deadline is the check-in; without
        # this a released desk could be taken back and never released again.
        reservation.checked_in_at = now
    try:
        reservation.save(update_fields=["status", "checked_in_at", "updated_at"])
    except IntegrityError as exc:
        # Both backends name the violated columns; only the BR-08 index contains user_id.
        if "user_id" in str(exc):
            raise ReservationError("You already have a desk reserved for that date.") from exc
        raise ReservationError("The selected resource is already confirmed for that date.") from exc


def notify_after_commit(action: str, reservation: Reservation) -> None:
    """Announce a state change once it is stored (H1: commit, then notify).

    Inside a transaction the event waits for the commit and is dropped on
    rollback, so nobody hears about a change that never happened. Outside a
    transaction Django runs it immediately.
    """
    transaction.on_commit(lambda: notify_reservation_event(action, reservation))


@transaction.atomic
def cancel_reservation(reservation: Reservation, *, actor) -> Reservation:
    reservation = Reservation.objects.select_for_update().select_related("user").get(pk=reservation.pk)

    if reservation.user_id != actor.id:
        raise ReservationError("You can only cancel your own reservation.")

    if reservation.status not in CANCELLABLE_STATUSES:
        raise ReservationError("Only a draft, pending or confirmed reservation can be cancelled.")
    _ensure_day_is_not_over(reservation.reservation_date)

    cancelled = [reservation]
    if (
        reservation.status == Reservation.Status.CONFIRMED
        and reservation.resource_type == Resource.ResourceType.DESK
    ):
        # Parking exists only next to a desk (BR-04), so it goes with it.
        cancelled += Reservation.objects.select_for_update().filter(
            user_id=reservation.user_id,
            reservation_date=reservation.reservation_date,
            resource_type=Resource.ResourceType.PARKING_SPOT,
            status=Reservation.Status.CONFIRMED,
        )
    for item in cancelled:
        item.status = Reservation.Status.CANCELLED
        item.save(update_fields=["status", "updated_at"])
        notify_after_commit("cancelled", item)
    return reservation


def _ensure_day_is_not_over(reservation_date) -> None:
    if reservation_date < timezone.localdate():
        raise ReservationError("That day is already over.")


def _ensure_booking_horizon(reservation_date) -> None:
    if reservation_date > timezone.localdate() + timedelta(days=settings.BOOKING_HORIZON_DAYS):
        raise ReservationError(f"Reservations can be made up to {settings.BOOKING_HORIZON_DAYS} days ahead.")


@transaction.atomic
def check_in(reservation: Reservation, *, actor) -> Reservation:
    """Owner confirms on the day that the desk is really used (OP-06, BR-09)."""
    reservation = Reservation.objects.select_for_update().get(pk=reservation.pk)

    if reservation.user_id != actor.id:
        raise ReservationError("You can only check in to your own reservation.")

    if (
        reservation.status != Reservation.Status.CONFIRMED
        or reservation.resource_type != Resource.ResourceType.DESK
    ):
        raise ReservationError("Only a confirmed desk reservation can be checked in.")

    if reservation.reservation_date != timezone.localdate():
        raise ReservationError("You can check in only on the day of the reservation.")

    if reservation.checked_in_at is None:
        reservation.checked_in_at = timezone.now()
        reservation.save(update_fields=["checked_in_at"])
    return reservation
