from django.urls import path

from . import views

urlpatterns = [
    path("trips/new/", views.trip_create_page, name="trip-create-page"),
    path("trips/<str:trip_id>/edit/", views.trip_edit_page, name="trip-edit-page"),
    path("api/v1/trips", views.trips_collection, name="api-trips"),
    path(
        "api/v1/trips/<str:trip_id>/period-warnings",
        views.trip_period_warnings,
        name="api-trip-period-warnings",
    ),
]
