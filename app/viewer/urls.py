from django.urls import path

from . import views

urlpatterns = [
    path("trips/<str:trip_id>/", views.trip_detail_page, name="trip-detail-page"),
    path("api/v1/trips/<str:trip_id>", views.trip_detail_api, name="api-trip-detail"),
]
