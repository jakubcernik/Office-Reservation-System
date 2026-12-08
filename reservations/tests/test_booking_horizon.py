from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from ..models import Reservation, Resource
from ..services import (
    ReservationError,
    cancel_reservation,
    confirm_reservation,
    create_reservation,
    decide_approval,
)


class BookingHorizonTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="alice", password="password12345")
        self.manager = get_user_model().objects.create_user(
            username="manager", password="password12345", is_staff=True
        )
        self.desk = Resource.objects.create(name="A01", resource_type=Resource.ResourceType.DESK)
        self.today = timezone.localdate()
        self.client.force_login(self.user)

    def test_last_day_of_the_horizon_can_be_reserved(self):
        reservation_date = self.today + timedelta(days=14)

        reservation = create_reservation(
            user=self.user, resource=self.desk, reservation_date=reservation_date
        )

        self.assertEqual(reservation.status, Reservation.Status.CONFIRMED)

    def test_date_beyond_the_horizon_is_refused_without_storing_a_reservation(self):
        reservation_date = self.today + timedelta(days=15)

        with self.assertRaisesMessage(ReservationError, "up to 14 days ahead"):
            create_reservation(user=self.user, resource=self.desk, reservation_date=reservation_date)

        self.assertFalse(Reservation.objects.exists())

    def test_reserve_page_refuses_a_date_beyond_the_horizon(self):
        reservation_date = self.today + timedelta(days=15)

        response = self.client.post(
            reverse("reservations:create_reservation"),
            {"resource_id": self.desk.pk, "reservation_date": reservation_date.isoformat()},
            follow=True,
        )

        self.assertContains(response, "up to 14 days ahead")
        self.assertFalse(Reservation.objects.exists())

    def test_existing_draft_beyond_the_horizon_cannot_be_confirmed(self):
        draft = Reservation.objects.create(
            user=self.user,
            resource=self.desk,
            reservation_date=self.today + timedelta(days=15),
            status=Reservation.Status.DRAFT,
        )

        with self.assertRaisesMessage(ReservationError, "up to 14 days ahead"):
            confirm_reservation(draft, actor=self.user)

        draft.refresh_from_db()
        self.assertEqual(draft.status, Reservation.Status.DRAFT)

    def test_existing_pending_request_beyond_the_horizon_can_be_approved(self):
        approval_desk = Resource.objects.create(
            name="VED-01",
            resource_type=Resource.ResourceType.DESK,
            requires_approval=True,
        )
        request = Reservation.objects.create(
            user=self.user,
            resource=approval_desk,
            reservation_date=self.today + timedelta(days=30),
            status=Reservation.Status.PENDING_APPROVAL,
        )

        approved = decide_approval(request, actor=self.manager, approve=True)

        self.assertEqual(approved.status, Reservation.Status.CONFIRMED)

    def test_existing_confirmed_reservation_beyond_the_horizon_can_be_cancelled(self):
        reservation = Reservation.objects.create(
            user=self.user,
            resource=self.desk,
            reservation_date=self.today + timedelta(days=30),
            status=Reservation.Status.CONFIRMED,
        )

        cancelled = cancel_reservation(reservation, actor=self.user)

        self.assertEqual(cancelled.status, Reservation.Status.CANCELLED)

    @override_settings(BOOKING_HORIZON_DAYS=2)
    def test_configured_horizon_moves_the_boundary(self):
        create_reservation(
            user=self.user,
            resource=self.desk,
            reservation_date=self.today + timedelta(days=2),
        )
        other_desk = Resource.objects.create(name="A02", resource_type=Resource.ResourceType.DESK)

        with self.assertRaisesMessage(ReservationError, "up to 2 days ahead"):
            create_reservation(
                user=self.user,
                resource=other_desk,
                reservation_date=self.today + timedelta(days=3),
            )

    def test_availability_page_hides_reserve_action_outside_the_horizon(self):
        reservation_date = self.today + timedelta(days=15)

        response = self.client.get(
            reverse("reservations:availability"),
            {"reservation_date": reservation_date.isoformat()},
        )

        self.assertContains(response, "up to 14 days ahead")
        self.assertContains(response, 'max="')
        self.assertNotContains(response, ">Reserve<")
        self.assertEqual(
            response.context["date_form"].fields["reservation_date"].widget.attrs["max"],
            (self.today + timedelta(days=14)).isoformat(),
        )


class BookingHorizonPersistenceTests(TransactionTestCase):
    def test_allowed_boundary_commits_and_over_limit_request_leaves_no_row(self):
        user = get_user_model().objects.create_user(username="integration", password="password12345")
        desk = Resource.objects.create(name="I01", resource_type=Resource.ResourceType.DESK)
        today = timezone.localdate()
        allowed_date = today + timedelta(days=14)
        rejected_date = today + timedelta(days=15)

        created = create_reservation(user=user, resource=desk, reservation_date=allowed_date)
        persisted = Reservation.objects.get(pk=created.pk)

        self.assertEqual(persisted.status, Reservation.Status.CONFIRMED)
        self.assertEqual(persisted.reservation_date, allowed_date)
        with self.assertRaisesMessage(ReservationError, "up to 14 days ahead"):
            create_reservation(user=user, resource=desk, reservation_date=rejected_date)
        self.assertFalse(
            Reservation.objects.filter(
                user=user, resource=desk, reservation_date=rejected_date
            ).exists()
        )
