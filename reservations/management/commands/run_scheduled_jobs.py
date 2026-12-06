from django.core.management.base import BaseCommand

from reservations.services import (
    complete_past_reservations,
    expire_stale_approvals,
    release_no_shows,
    retry_failed_notifications,
)


class Command(BaseCommand):
    help = "Expire undecided requests, release desks without check-in, close past days, retry failed e-mails."

    def handle(self, *args, **options):
        self.stdout.write(
            f"expired={expire_stale_approvals()} "
            f"released={release_no_shows()} "
            f"completed={complete_past_reservations()} "
            f"emails_resent={retry_failed_notifications()}"
        )
