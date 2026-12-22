from django.urls import path

from . import views

urlpatterns = [
    path("trips/<str:trip_id>/places/new/", views.place_create_page, name="place-create-page"),
    path("trips/<str:trip_id>/places/<str:place_id>/edit/", views.place_edit_page, name="place-edit-page"),
    path("api/v1/trips/<str:trip_id>/places/preview", views.place_preview_api, name="api-place-preview"),
    path("api/v1/trips/<str:trip_id>/places/reset-order", views.places_reset_order_api, name="api-places-reset-order"),
    path("api/v1/trips/<str:trip_id>/places", views.places_collection_api, name="api-places"),
    path("api/v1/trips/<str:trip_id>/places/<str:place_id>", views.place_item_api, name="api-place-item"),
    path("api/v1/trips/<str:trip_id>/places/<str:place_id>/move", views.place_move_api, name="api-place-move"),
]
