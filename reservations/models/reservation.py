from django.conf import settings
from django.db import models
from django.db.models import Q

from .resource import Resource


class Reservation(models.Model):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        PENDING_APPROVAL = "PENDING_APPROVAL", "Waiting for approval"
        CONFIRMED = "CONFIRMED", "Confirmed"
        REJECTED = "REJECTED", "Rejected"
        EXPIRED = "EXPIRED", "Expired"
        CANCELLED = "CANCELLED", "Cancelled"
        NO_SHOW = "NO_SHOW", "Released (no check-in)"
        COMPLETED = "COMPLETED", "Completed"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reservations")
    resource = models.ForeignKey(Resource, on_delete=models.PROTECT, related_name="reservations")
    # Copy of resource.resource_type: a unique index cannot reach into another
    # table, and BR-08 (one desk per user and day) needs one.
    resource_type = models.CharField(max_length=20, choices=Resource.ResourceType.choices, editable=False)
    reservation_date = models.DateField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    checked_in_at = models.DateTimeField(null=True, blank=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-reservation_date", "-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["resource", "reservation_date"],
                condition=Q(status="CONFIRMED"),
                name="unique_confirmed_resource_date",
            ),
            models.UniqueConstraint(
                fields=["user", "reservation_date"],
                condition=Q(status="CONFIRMED", resource_type="DESK"),
                name="unique_confirmed_desk_user_date",
            ),
        ]
        indexes = [
            models.Index(fields=["user", "reservation_date", "status"]),
            models.Index(fields=["resource", "reservation_date", "status"]),
        ]

    def __str__(self) -> str:
        return f"{self.user} - {self.resource} - {self.reservation_date} ({self.status})"

    def save(self, *args, **kwargs):
        if self._state.adding:
            self.resource_type = self.resource.resource_type
        super().save(*args, **kwargs)
