"""Notification Integration — the only place that sends reservation e-mails (RULE-2).

The reservation outcome never depends on delivery: a failed send is logged,
stored as ``FailedNotification`` and retried later by ``retry_failed_notifications``
(run from the scheduled command).
"""

import logging

from django.core.mail import send_mail

from ..models import FailedNotification, Reservation

logger = logging.getLogger(__name__)

#: A notification that failed this many times is kept for inspection, not retried.
MAX_ATTEMPTS = 5


def notify_reservation_event(action: str, reservation: Reservation) -> bool:
    """Send one reservation e-mail; on failure queue it for a retry.

    Returns ``True`` when the e-mail was handed to the mail backend. Callers
    must ignore the result: a failed notification may not change the reservation.
    """
    try:
        _send(action, reservation)
    except Exception as exc:
        logger.exception("Notification delivery failed action=%s reservation id=%s", action, reservation.pk)
        FailedNotification.objects.create(reservation=reservation, action=action, last_error=str(exc))
        return False
    return True


def retry_failed_notifications() -> int:
    """Try every queued notification once more; return how many were delivered."""
    delivered = 0
    for failed in FailedNotification.objects.filter(attempts__lt=MAX_ATTEMPTS).select_related(
        "reservation__user", "reservation__resource"
    ):
        try:
            _send(failed.action, failed.reservation)
        except Exception as exc:
            failed.attempts += 1
            failed.last_error = str(exc)
            failed.save(update_fields=["attempts", "last_error", "updated_at"])
            continue
        failed.delete()
        delivered += 1
    return delivered


def _send(action: str, reservation: Reservation) -> None:
    logger.info(
        "%s reservation id=%s user=%s resource=%s date=%s status=%s",
        action,
        reservation.pk,
        reservation.user_id,
        reservation.resource_id,
        reservation.reservation_date,
        reservation.status,
    )
    if not reservation.user.email:
        return
    send_mail(
        subject=f"Reservation {action}: {reservation.resource} on {reservation.reservation_date}",
        message=(
            f"{reservation.resource}, {reservation.reservation_date}: {action}.\n"
            f"Current status: {reservation.get_status_display()}."
        ),
        from_email=None,
        recipient_list=[reservation.user.email],
    )
