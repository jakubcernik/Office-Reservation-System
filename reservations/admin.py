from django.contrib import admin

from .models import FailedNotification, Reservation, Resource


@admin.register(Resource)
class ResourceAdmin(admin.ModelAdmin):
    list_display = ("name", "resource_type", "location", "is_active", "requires_approval")
    list_filter = ("resource_type", "is_active", "requires_approval")
    search_fields = ("name", "location")
    ordering = ("resource_type", "name")

    def get_readonly_fields(self, request, obj=None):
        # Reservations keep a copy of the type (BR-08 index), so it is fixed once created.
        return ("resource_type",) if obj else ()


@admin.register(Reservation)
class ReservationAdmin(admin.ModelAdmin):
    list_display = ("user", "resource", "reservation_date", "status", "checked_in_at", "created_at")
    list_filter = ("status", "reservation_date", "resource__resource_type")
    search_fields = ("user__username", "user__first_name", "user__last_name", "resource__name")
    autocomplete_fields = ("user", "resource")
    date_hierarchy = "reservation_date"
    # A new reservation always starts as DRAFT; the application confirms it.
    readonly_fields = ("status",)

    def has_change_permission(self, request, obj=None):
        # Editing here would skip the allocation rules (risk R-01): state, owner,
        # resource and day change only through the service layer.
        return False


@admin.register(FailedNotification)
class FailedNotificationAdmin(admin.ModelAdmin):
    list_display = ("reservation", "action", "attempts", "last_error", "updated_at")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
