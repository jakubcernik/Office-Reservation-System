import django.db.models.deletion
from django.db import migrations, models
from django.db.models import OuterRef, Q, Subquery
from django.utils import timezone


def copy_resource_type(apps, schema_editor):
    Reservation = apps.get_model("reservations", "Reservation")
    Resource = apps.get_model("reservations", "Resource")
    resource_type = Subquery(Resource.objects.filter(pk=OuterRef("resource_id")).values("resource_type")[:1])
    # Days that ended before check-in existed count as used, otherwise the
    # first no-show run would release the whole history and e-mail everyone.
    past_confirmed = Q(status="CONFIRMED", reservation_date__lt=timezone.localdate())
    # Each row is updated once: PostgreSQL refuses the ALTER TABLE below after
    # a second update of the same row in this transaction.
    Reservation.objects.exclude(past_confirmed).update(resource_type=resource_type)
    Reservation.objects.filter(past_confirmed).update(resource_type=resource_type, status="COMPLETED")


class Migration(migrations.Migration):

    dependencies = [
        ("reservations", "0002_approval_process"),
    ]

    operations = [
        migrations.AddField(
            model_name="reservation",
            name="resource_type",
            field=models.CharField(
                choices=[("DESK", "Desk"), ("PARKING", "Parking spot")], default="DESK", editable=False, max_length=20
            ),
            preserve_default=False,
        ),
        migrations.RunPython(copy_resource_type, migrations.RunPython.noop),
        migrations.AddField(
            model_name="reservation",
            name="checked_in_at",
            field=models.DateTimeField(blank=True, editable=False, null=True),
        ),
        migrations.AlterField(
            model_name="reservation",
            name="status",
            field=models.CharField(
                choices=[
                    ("DRAFT", "Draft"),
                    ("PENDING_APPROVAL", "Waiting for approval"),
                    ("CONFIRMED", "Confirmed"),
                    ("REJECTED", "Rejected"),
                    ("EXPIRED", "Expired"),
                    ("CANCELLED", "Cancelled"),
                    ("NO_SHOW", "Released (no check-in)"),
                    ("COMPLETED", "Completed"),
                ],
                default="DRAFT",
                max_length=20,
            ),
        ),
        migrations.AddConstraint(
            model_name="reservation",
            constraint=models.UniqueConstraint(
                condition=models.Q(("resource_type", "DESK"), ("status", "CONFIRMED")),
                fields=("user", "reservation_date"),
                name="unique_confirmed_desk_user_date",
            ),
        ),
        migrations.CreateModel(
            name="FailedNotification",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("action", models.CharField(max_length=40)),
                ("attempts", models.PositiveSmallIntegerField(default=1)),
                ("last_error", models.TextField(blank=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "reservation",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="failed_notifications",
                        to="reservations.reservation",
                    ),
                ),
            ],
            options={"ordering": ["created_at"]},
        ),
    ]
