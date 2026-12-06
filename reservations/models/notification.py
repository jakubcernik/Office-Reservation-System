from django.db import models

from .reservation import Reservation


class FailedNotification(models.Model):
    """A reservation e-mail that could not be sent and waits for a retry."""

    reservation = models.ForeignKey(Reservation, on_delete=models.CASCADE, related_name="failed_notifications")
    action = models.CharField(max_length=40)
    attempts = models.PositiveSmallIntegerField(default=1)
    last_error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"{self.action} reservation {self.reservation_id} ({self.attempts} attempts)"
