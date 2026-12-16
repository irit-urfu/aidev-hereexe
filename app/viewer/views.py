from uuid import UUID

from django.http import Http404, JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from config.api import api_error, parse_viewer_tz, protected_endpoint
from trips.models import Trip
from users.access import AuthenticationRequired, TripNotFound, require_actor, require_owned_trip
from viewer.services import list_trips, trip_detail


def _parse_trip_uuid(raw_id: str) -> UUID | None:
    try:
        return UUID(raw_id)
    except (ValueError, TypeError):
        return None


def _trip_not_found():
    return api_error(404, "trip_not_found", "Поездка не найдена")


def handle_trips_list(request, actor_id):
    viewer_tz = parse_viewer_tz(request)
    if viewer_tz is None:
        return api_error(422, "invalid_timezone", "Некорректный часовой пояс")
    return JsonResponse({"trips": list_trips(actor_id, viewer_tz)}, status=200)


@protected_endpoint(["GET", "PATCH", "DELETE"])
def trip_detail_api(request, actor_id, trip_id):
    if request.method in ("PATCH", "DELETE"):
        from trips.views import trip_item_api

        return trip_item_api(request, trip_id)

    parsed_id = _parse_trip_uuid(trip_id)
    if parsed_id is None:
        return _trip_not_found()

    viewer_tz = parse_viewer_tz(request)
    if viewer_tz is None:
        return api_error(422, "invalid_timezone", "Некорректный часовой пояс")

    try:
        detail = trip_detail(actor_id, parsed_id, viewer_tz)
    except TripNotFound:
        return _trip_not_found()
    return JsonResponse(detail, status=200)


@require_GET
@never_cache
def trip_detail_page(request, trip_id):
    try:
        actor_id = require_actor(request)
    except AuthenticationRequired:
        return redirect("login-page")

    parsed_id = _parse_trip_uuid(trip_id)
    if parsed_id is None:
        raise Http404("Поездка не найдена")

    try:
        require_owned_trip(actor_id, parsed_id)
    except TripNotFound as exc:
        raise Http404("Поездка не найдена") from exc

    trip = Trip.objects.get(pk=parsed_id)
    return render(
        request,
        "viewer/trip_detail.html",
        {"trip": trip},
    )
