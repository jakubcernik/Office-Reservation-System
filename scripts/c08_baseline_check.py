"""C08 test cases TC-C08-01 and TC-C08-02 (docs/evidence.md, section 10).

Run against an empty, migrated database of your own, never shared data:

    DATABASE_URL=postgresql://postgres@127.0.0.1:54329/postgres python manage.py shell < scripts/c08_baseline_check.py

Requests go through the real pages (login, Reserve button); the script only
prints what it observed. The verdict is made against the expected results
written in the document before the run.
"""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.messages import get_messages
from django.test import Client
from django.utils import timezone

from reservations.models import Reservation, Resource

PASSWORD = "c08-check-12345"
today = timezone.localdate()


def reset():
    Reservation.objects.all().delete()
    for name in ("tc_alice", "tc_bob"):
        get_user_model().objects.filter(username=name).delete()
        get_user_model().objects.create_user(name, password=PASSWORD)
    for name in ("A01", "A02"):
        Resource.objects.get_or_create(name=name, defaults={"resource_type": Resource.ResourceType.DESK})


def reserve(username, resource_name, days_ahead):
    client = Client(SERVER_NAME="localhost")
    assert client.login(username=username, password=PASSWORD)
    response = client.post(
        "/reservations/create/",
        {"resource_id": Resource.objects.get(name=resource_name).pk, "reservation_date": today + timedelta(days=days_ahead)},
    )
    return response.status_code, [str(message) for message in get_messages(response.wsgi_request)]


def stored():
    return [
        (r.user.username, r.resource.name, (r.reservation_date - today).days, r.status)
        for r in Reservation.objects.select_related("user", "resource").order_by("pk")
    ]


for run in (1, 2):
    print(f"--- TC-C08-01, run {run}")
    reset()
    print("step 1 stored:", stored())
    print("step 2 response:", reserve("tc_alice", "A01", 60))
    print("step 3 stored:", stored())
    print("step 4 response:", reserve("tc_alice", "A02", 1))
    print("step 5 stored:", stored())

    print(f"--- TC-C08-02, run {run}")
    reset()
    print("step 1 response:", reserve("tc_alice", "A01", 1))
    print("step 2 stored:", stored())
    print("step 3 response:", reserve("tc_bob", "A01", 1))
    print("step 4 stored:", stored())
