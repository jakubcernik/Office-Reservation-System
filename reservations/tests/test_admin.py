"""Risk R-01: Django admin cannot be used to get around the reservation rules."""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from ..models import Reservation, Resource


class ReservationAdminTests(TestCase):
    def setUp(self):
        self.admin = get_user_model().objects.create_superuser(username="admin", password="password12345")
        self.desk = Resource.objects.create(name="A01", resource_type=Resource.ResourceType.DESK)
        self.parking = Resource.objects.create(name="P01", resource_type=Resource.ResourceType.PARKING_SPOT)
        self.client.force_login(self.admin)

    def _form(self, resource, **extra):
        return {
            "user": self.admin.pk,
            "resource": resource.pk,
            "reservation_date": timezone.localdate().isoformat(),
            **extra,
        }

    def test_existing_reservation_cannot_be_changed(self):
        draft = Reservation.objects.create(
            user=self.admin, resource=self.parking, reservation_date=timezone.localdate()
        )
        url = reverse("admin:reservations_reservation_change", args=[draft.pk])

        self.assertNotContains(self.client.get(url), 'name="status"')
        response = self.client.post(url, self._form(self.parking, status="CONFIRMED"))

        self.assertEqual(response.status_code, 403)
        draft.refresh_from_db()
        self.assertEqual(draft.status, Reservation.Status.DRAFT)

    def test_new_reservation_is_always_a_draft(self):
        response = self.client.post(
            reverse("admin:reservations_reservation_add"), self._form(self.parking, status="CONFIRMED")
        )

        self.assertEqual(response.status_code, 302)
        created = Reservation.objects.get()
        self.assertEqual(created.status, Reservation.Status.DRAFT)
        self.assertEqual(created.resource_type, Resource.ResourceType.PARKING_SPOT)

    def test_resource_type_is_fixed_after_creation(self):
        url = reverse("admin:reservations_resource_change", args=[self.desk.pk])

        self.client.post(url, {"name": "A01", "resource_type": "PARKING", "location": "", "is_active": "on"})

        self.desk.refresh_from_db()
        self.assertEqual(self.desk.resource_type, Resource.ResourceType.DESK)
