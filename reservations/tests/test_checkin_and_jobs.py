"""Check-in (OP-06, BR-09), no-show release (BR-10), nightly expiry (BR-06) and e-mail retry."""

from datetime import datetime, time, timedelta
from io import StringIO
from unittest import mock

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from ..integrations.notifications import MAX_ATTEMPTS, notify_reservation_event
from ..models import FailedNotification, Reservation, Resource
from ..services import (
    ReservationError,
    available_resources_for_date,
    check_in,
    create_reservation,
    release_no_shows,
    retry_failed_notifications,
)


def _at(hour, minute=0):
    return timezone.make_aware(datetime.combine(timezone.localdate(), time(hour, minute)))


def _clock(hour, minute=0):
    return mock.patch("django.utils.timezone.localtime", return_value=_at(hour, minute))


class CheckInTests(TestCase):
    def setUp(self):
        users = get_user_model().objects
        self.user = users.create_user(username="alice", password="password12345", email="alice@example.com")
        self.other_user = users.create_user(username="bob", password="password12345")
        self.desk = Resource.objects.create(name="A01", resource_type=Resource.ResourceType.DESK)
        self.parking = Resource.objects.create(name="P01", resource_type=Resource.ResourceType.PARKING_SPOT)
        self.today = timezone.localdate()

    def _booked_at(self, hour, user, resource, reservation_date=None):
        with _clock(hour):
            return create_reservation(user=user, resource=resource, reservation_date=reservation_date or self.today)

    def _booked_before_deadline(self, user, resource, reservation_date=None):
        return self._booked_at(8, user, resource, reservation_date)

    def _release_at(self, hour, minute=0):
        with _clock(hour, minute):
            return release_no_shows()

    def test_owner_checks_in_on_the_day(self):
        desk = self._booked_before_deadline(self.user, self.desk)

        checked = check_in(desk, actor=self.user)

        self.assertIsNotNone(checked.checked_in_at)
        self.assertEqual(checked.status, Reservation.Status.CONFIRMED)

    def test_check_in_is_refused_for_strangers_other_days_and_parking(self):
        desk = self._booked_before_deadline(self.user, self.desk)
        parking = self._booked_before_deadline(self.user, self.parking)
        tomorrow = self._booked_before_deadline(
            self.other_user, self.desk, reservation_date=self.today + timedelta(days=1)
        )

        for reservation, actor in ((desk, self.other_user), (parking, self.user), (tomorrow, self.other_user)):
            with self.subTest(reservation=reservation), self.assertRaises(ReservationError):
                check_in(reservation, actor=actor)
        self.assertFalse(Reservation.objects.filter(checked_in_at__isnull=False).exists())

    def test_nothing_is_released_before_the_deadline(self):
        self._booked_before_deadline(self.user, self.desk)

        self.assertEqual(self._release_at(9, 59), 0)

    def test_desk_without_check_in_is_released_with_its_parking(self):
        desk = self._booked_before_deadline(self.user, self.desk)
        parking = self._booked_before_deadline(self.user, self.parking)

        with self.captureOnCommitCallbacks(execute=True):
            released = self._release_at(10)

        self.assertEqual(released, 2)
        for reservation in (desk, parking):
            reservation.refresh_from_db()
            self.assertEqual(reservation.status, Reservation.Status.NO_SHOW)
        self.assertIn(self.desk, available_resources_for_date(self.today))
        self.assertEqual(len(mail.outbox), 2)
        self.assertIn("released", mail.outbox[0].subject)

    def test_checked_in_late_booked_and_future_desks_are_kept(self):
        checked = self._booked_before_deadline(self.user, self.desk)
        check_in(checked, actor=self.user)
        late_desk = Resource.objects.create(name="A02", resource_type=Resource.ResourceType.DESK)
        late = self._booked_at(11, self.other_user, late_desk)
        self.assertIsNotNone(late.checked_in_at)
        future = self._booked_before_deadline(
            self.other_user, self.desk, reservation_date=self.today + timedelta(days=1)
        )

        self.assertEqual(self._release_at(12), 0)
        for reservation in (checked, late, future):
            reservation.refresh_from_db()
            self.assertEqual(reservation.status, Reservation.Status.CONFIRMED)

    def test_released_desk_can_be_booked_by_someone_else(self):
        self._booked_before_deadline(self.user, self.desk)
        self._release_at(10)

        taken = self._booked_at(10, self.other_user, self.desk)

        self.assertEqual(taken.status, Reservation.Status.CONFIRMED)

    def test_taking_a_released_desk_back_counts_as_check_in(self):
        self._booked_before_deadline(self.user, self.desk)
        self._release_at(10)

        again = self._booked_at(10, self.user, self.desk)

        self.assertIsNotNone(again.checked_in_at)
        self.assertEqual(self._release_at(11), 0)

    def test_missed_morning_run_is_caught_up_the_next_day(self):
        desk = self._booked_before_deadline(self.user, self.desk)
        used = self._booked_before_deadline(self.other_user, Resource.objects.create(name="A03", resource_type="DESK"))
        check_in(used, actor=self.other_user)
        Reservation.objects.update(reservation_date=self.today - timedelta(days=1))

        call_command("run_scheduled_jobs", stdout=StringIO())

        desk.refresh_from_db()
        used.refresh_from_db()
        self.assertEqual(desk.status, Reservation.Status.NO_SHOW)
        self.assertEqual(used.status, Reservation.Status.COMPLETED)

    def test_check_in_button_checks_in(self):
        desk = self._booked_before_deadline(self.user, self.desk)
        self.client.force_login(self.user)

        page = self.client.get(reverse("reservations:my_reservations"))
        self.assertContains(page, reverse("reservations:check_in", args=[desk.pk]))
        self.client.post(reverse("reservations:check_in", args=[desk.pk]))

        desk.refresh_from_db()
        self.assertIsNotNone(desk.checked_in_at)
        self.assertNotContains(
            self.client.get(reverse("reservations:my_reservations")),
            reverse("reservations:check_in", args=[desk.pk]),
        )


class ScheduledJobsTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="alice", password="password12345", email="alice@example.com"
        )
        self.desk = Resource.objects.create(
            name="VED-01", resource_type=Resource.ResourceType.DESK, requires_approval=True
        )
        self.today = timezone.localdate()

    def test_command_expires_requests_without_anyone_opening_a_page(self):
        stale = Reservation.objects.create(
            user=self.user,
            resource=self.desk,
            reservation_date=self.today - timedelta(days=1),
            status=Reservation.Status.PENDING_APPROVAL,
        )
        waiting = create_reservation(user=self.user, resource=self.desk, reservation_date=self.today)
        out = StringIO()

        with self.captureOnCommitCallbacks(execute=True):
            call_command("run_scheduled_jobs", stdout=out)

        stale.refresh_from_db()
        waiting.refresh_from_db()
        self.assertEqual(stale.status, Reservation.Status.EXPIRED)
        self.assertEqual(waiting.status, Reservation.Status.PENDING_APPROVAL)
        self.assertIn("expired=1", out.getvalue())
        self.assertIn("expired", mail.outbox[-1].subject)

    def test_command_expires_forgotten_drafts_silently(self):
        draft = Reservation.objects.create(
            user=self.user, resource=self.desk, reservation_date=self.today - timedelta(days=1)
        )

        with self.captureOnCommitCallbacks(execute=True):
            call_command("run_scheduled_jobs", stdout=StringIO())

        draft.refresh_from_db()
        self.assertEqual(draft.status, Reservation.Status.EXPIRED)
        self.assertEqual(mail.outbox, [])

    def test_pages_no_longer_expire_requests(self):
        stale = Reservation.objects.create(
            user=self.user,
            resource=self.desk,
            reservation_date=self.today - timedelta(days=1),
            status=Reservation.Status.PENDING_APPROVAL,
        )
        self.client.force_login(self.user)

        self.client.get(reverse("reservations:availability"))
        self.client.get(reverse("reservations:my_reservations"))

        stale.refresh_from_db()
        self.assertEqual(stale.status, Reservation.Status.PENDING_APPROVAL)


class NotificationEmailTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(
            username="alice", password="password12345", email="alice@example.com"
        )
        self.desk = Resource.objects.create(name="A01", resource_type=Resource.ResourceType.DESK)
        self.reservation = Reservation.objects.create(
            user=self.user, resource=self.desk, reservation_date=timezone.localdate()
        )

    def test_reserving_sends_an_email_to_the_owner(self):
        other_desk = Resource.objects.create(name="A02", resource_type=Resource.ResourceType.DESK)

        with self.captureOnCommitCallbacks(execute=True):
            create_reservation(
                user=self.user, resource=other_desk, reservation_date=timezone.localdate() + timedelta(days=1)
            )

        self.assertEqual(mail.outbox[0].to, ["alice@example.com"])
        self.assertIn("confirmed", mail.outbox[0].subject)

    def test_user_without_email_gets_no_message_and_no_retry(self):
        self.user.email = ""
        self.user.save()

        self.assertTrue(notify_reservation_event("confirmed", self.reservation))
        self.assertEqual(mail.outbox, [])
        self.assertFalse(FailedNotification.objects.exists())

    def test_failed_email_is_queued_and_sent_by_the_retry(self):
        with mock.patch("reservations.integrations.notifications.send_mail", side_effect=OSError("smtp down")):
            self.assertFalse(notify_reservation_event("confirmed", self.reservation))
        failed = FailedNotification.objects.get()
        self.assertEqual((failed.action, failed.attempts, failed.last_error), ("confirmed", 1, "smtp down"))

        self.assertEqual(retry_failed_notifications(), 1)

        self.assertEqual(len(mail.outbox), 1)
        self.assertFalse(FailedNotification.objects.exists())

    def test_retry_gives_up_after_the_last_attempt(self):
        with mock.patch("reservations.integrations.notifications.send_mail", side_effect=OSError("smtp down")):
            notify_reservation_event("confirmed", self.reservation)
            for _ in range(MAX_ATTEMPTS):
                retry_failed_notifications()

        self.assertEqual(FailedNotification.objects.get().attempts, MAX_ATTEMPTS)
        self.assertEqual(retry_failed_notifications(), 0)
        self.assertEqual(mail.outbox, [])
