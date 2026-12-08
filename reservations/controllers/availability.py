from datetime import timedelta

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.utils import timezone

from ..services import (
    VIEWBOX,
    active_resources,
    available_resources_for_date,
    current_user_reservations,
    floor_plan_spots,
)
from .forms import AvailabilityForm, ReservationCreationForm


@login_required
def availability(request: HttpRequest) -> HttpResponse:
    today = timezone.localdate()
    latest_bookable_date = today + timedelta(days=settings.BOOKING_HORIZON_DAYS)
    form = AvailabilityForm(request.GET or None)
    if form.is_valid():
        reservation_date = form.cleaned_data["reservation_date"]
    else:
        reservation_date = timezone.localdate()
        form = AvailabilityForm(initial={"reservation_date": reservation_date})
    form.fields["reservation_date"].widget.attrs["max"] = latest_bookable_date.isoformat()

    available_resources = available_resources_for_date(reservation_date)
    resources = [
        {
            "resource": resource,
            "reservation_form": ReservationCreationForm(
                initial={"resource_id": resource.pk, "reservation_date": reservation_date}
            ),
        }
        for resource in available_resources
    ]
    user_reservations = current_user_reservations(request.user).filter(reservation_date=reservation_date)

    context = {
        "date_form": form,
        "selected_date": reservation_date,
        "today": today,
        "latest_bookable_date": latest_bookable_date,
        "booking_horizon_days": settings.BOOKING_HORIZON_DAYS,
        "can_book_selected_date": today <= reservation_date <= latest_bookable_date,
        "available_resources": resources,
        "user_reservations": user_reservations,
        "floor_plan_spots": floor_plan_spots(
            active_resources(),
            [resource.pk for resource in available_resources],
            user_reservations,
        ),
        "floor_plan_viewbox": f"0 0 {VIEWBOX[0]} {VIEWBOX[1]}",
    }
    return render(request, "reservations/availability.html", context)
