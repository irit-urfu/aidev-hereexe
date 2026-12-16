from django.urls import include, path


urlpatterns = [
    path("", include("users.urls")),
    path("", include("trips.urls")),
    path("", include("itinerary.urls")),
    path("", include("finance.urls")),
    path("", include("viewer.urls")),
]
