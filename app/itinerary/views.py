from uuid import UUID
from zoneinfo import available_timezones

from django.http import Http404, JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from config.api import (
    api_error,
    bad_request,
    execute_idempotent_write,
    json_object,
    parse_viewer_tz,
    protected_endpoint,
)
from itinerary.models import Place
from itinerary.services import (
    PlaceNotFound,
    PlaceValidationError,
    create_place,
    delete_place,
    move_place,
    preview_place,
    reset_places_order,
    update_place,
)
from itinerary.timezone_utils import TimeAmbiguousError, TimeGapError, TimeOffsetError
from trips.models import Trip
from users.access import AuthenticationRequired, TripNotFound, require_actor, require_owned_trip


def _parse_uuid(raw_id: str) -> UUID | None:
    try:
        return UUID(raw_id)
    except (ValueError, TypeError):
        return None


def _trip_owner_error(actor_id, trip_id):
    try:
        require_owned_trip(actor_id, trip_id)
    except TripNotFound:
        return api_error(404, "trip_not_found", "Поездка не найдена")
    return None


def _handle_time_or_validation_error(exc: Exception):
    if isinstance(exc, PlaceValidationError):
        return api_error(422, "validation", "Проверьте заполнение полей", fields=exc.fields)
    if isinstance(exc, TimeOffsetError):
        return api_error(
            422,
            "validation",
            "Проверьте заполнение полей",
            fields={exc.field: "Смещение не соответствует местному времени"},
        )
    if isinstance(exc, TimeGapError):
        return api_error(
            422,
            "time_gap",
            "Такого местного времени не существует",
            fields={exc.field: "Такого местного времени не существует"},
        )
    if isinstance(exc, TimeAmbiguousError):
        return api_error(
            422,
            "time_ambiguous",
            "Выберите вариант местного времени",
            options={exc.field: exc.options},
        )
    raise exc


def _timezone_choices(selected_tz: str | None = None) -> list[str]:
    zones = {
        tz for tz in available_timezones() if "/" in tz and not tz.startswith("Etc/")
    }
    zones.add("UTC")
    if selected_tz:
        zones.add(selected_tz)
    return sorted(zones)


@require_GET
@never_cache
def place_create_page(request, trip_id):
    try:
        actor_id = require_actor(request)
    except AuthenticationRequired:
        return redirect("login-page")

    parsed_trip = _parse_uuid(trip_id)
    if parsed_trip is None:
        raise Http404("Поездка не найдена")

    try:
        require_owned_trip(actor_id, parsed_trip)
    except TripNotFound as exc:
        raise Http404("Поездка не найдена") from exc

    trip = Trip.objects.get(pk=parsed_trip)
    timezones = _timezone_choices("Europe/London")
    return render(
        request,
        "itinerary/place_form.html",
        {
            "page_title": "Добавить место",
            "mode": "create",
            "trip": trip,
            "timezones": timezones,
            "default_tz": "Europe/London",
            "cancel_url": f"/trips/{trip.pk}/",
            "submit_url": f"/api/v1/trips/{trip.pk}/places",
            "submit_method": "POST",
            "preview_url": f"/api/v1/trips/{trip.pk}/places/preview",
        },
    )


@protected_endpoint(["POST"])
def place_preview_api(request, actor_id, trip_id):
    parsed_trip = _parse_uuid(trip_id)
    if parsed_trip is None:
        return api_error(404, "trip_not_found", "Поездка не найдена")
    owner_error = _trip_owner_error(actor_id, parsed_trip)
    if owner_error is not None:
        return owner_error

    viewer_tz = parse_viewer_tz(request)
    if viewer_tz is None:
        return api_error(422, "invalid_timezone", "Некорректный часовой пояс")

    data = json_object(request)
    if data is None:
        return bad_request()

    place_id = None
    if "placeId" in data and data["placeId"] is not None:
        place_id = _parse_uuid(str(data["placeId"]))
        if place_id is None:
            return api_error(404, "place_not_found", "Место не найдено")

    try:
        result = preview_place(actor_id, parsed_trip, viewer_tz, data, place_id=place_id)
    except TripNotFound:
        return api_error(404, "trip_not_found", "Поездка не найдена")
    except PlaceNotFound:
        return api_error(404, "place_not_found", "Место не найдено")
    except (PlaceValidationError, TimeGapError, TimeAmbiguousError, TimeOffsetError) as exc:
        return _handle_time_or_validation_error(exc)
    return JsonResponse(result, status=200)


@require_GET
@never_cache
def place_edit_page(request, trip_id, place_id):
    try:
        actor_id = require_actor(request)
    except AuthenticationRequired:
        return redirect("login-page")

    parsed_trip = _parse_uuid(trip_id)
    parsed_place = _parse_uuid(place_id)
    if parsed_trip is None or parsed_place is None:
        raise Http404("Место не найдено")

    try:
        require_owned_trip(actor_id, parsed_trip)
    except TripNotFound as exc:
        raise Http404("Поездка не найдена") from exc

    place = Place.objects.filter(pk=parsed_place, trip_id=parsed_trip).first()
    if place is None:
        raise Http404("Место не найдено")

    trip = Trip.objects.get(pk=parsed_trip)
    timezones = _timezone_choices(place.timezone)
    return render(
        request,
        "itinerary/place_form.html",
        {
            "page_title": "Редактировать место",
            "mode": "edit",
            "trip": trip,
            "place": place,
            "timezones": timezones,
            "default_tz": place.timezone,
            "cancel_url": f"/trips/{trip.pk}/",
            "submit_url": f"/api/v1/trips/{trip.pk}/places/{place.pk}",
            "submit_method": "PATCH",
            "preview_url": f"/api/v1/trips/{trip.pk}/places/preview",
        },
    )


@protected_endpoint(["PATCH", "DELETE"])
def place_item_api(request, actor_id, trip_id, place_id):
    parsed_trip = _parse_uuid(trip_id)
    if parsed_trip is None:
        return api_error(404, "trip_not_found", "Поездка не найдена")
    owner_error = _trip_owner_error(actor_id, parsed_trip)
    if owner_error is not None:
        return owner_error
    parsed_place = _parse_uuid(place_id)
    if parsed_place is None:
        return api_error(404, "place_not_found", "Место не найдено")

    if request.method == "DELETE":
        try:
            return execute_idempotent_write(
                request,
                actor_id,
                lambda: (200, delete_place(actor_id, parsed_trip, parsed_place)),
            )
        except TripNotFound:
            return api_error(404, "trip_not_found", "Поездка не найдена")
        except PlaceNotFound:
            return api_error(404, "place_not_found", "Место не найдено")

    data = json_object(request)
    if data is None:
        return bad_request()

    try:
        return execute_idempotent_write(
            request,
            actor_id,
            lambda: (200, update_place(actor_id, parsed_trip, parsed_place, data)),
        )
    except TripNotFound:
        return api_error(404, "trip_not_found", "Поездка не найдена")
    except PlaceNotFound:
        return api_error(404, "place_not_found", "Место не найдено")
    except (PlaceValidationError, TimeGapError, TimeAmbiguousError, TimeOffsetError) as exc:
        return _handle_time_or_validation_error(exc)


@protected_endpoint(["POST"])
def place_move_api(request, actor_id, trip_id, place_id):
    parsed_trip = _parse_uuid(trip_id)
    if parsed_trip is None:
        return api_error(404, "trip_not_found", "Поездка не найдена")
    owner_error = _trip_owner_error(actor_id, parsed_trip)
    if owner_error is not None:
        return owner_error
    parsed_place = _parse_uuid(place_id)
    if parsed_place is None:
        return api_error(404, "place_not_found", "Место не найдено")

    data = json_object(request)
    if data is None:
        return bad_request()

    direction = data.get("direction")
    if not isinstance(direction, str):
        return api_error(
            422,
            "validation",
            "Проверьте заполнение полей",
            fields={"direction": "Укажите направление up или down"},
        )

    try:
        return execute_idempotent_write(
            request,
            actor_id,
            lambda: (200, move_place(actor_id, parsed_trip, parsed_place, direction)),
        )
    except TripNotFound:
        return api_error(404, "trip_not_found", "Поездка не найдена")
    except PlaceNotFound:
        return api_error(404, "place_not_found", "Место не найдено")
    except PlaceValidationError as exc:
        return api_error(422, "validation", "Проверьте заполнение полей", fields=exc.fields)


@protected_endpoint(["POST"])
def places_reset_order_api(request, actor_id, trip_id):
    parsed_trip = _parse_uuid(trip_id)
    if parsed_trip is None:
        return api_error(404, "trip_not_found", "Поездка не найдена")
    owner_error = _trip_owner_error(actor_id, parsed_trip)
    if owner_error is not None:
        return owner_error

    if request.body:
        data = json_object(request)
        if data is None or data != {}:
            return bad_request()

    try:
        return execute_idempotent_write(
            request,
            actor_id,
            lambda: (200, reset_places_order(actor_id, parsed_trip)),
        )
    except TripNotFound:
        return api_error(404, "trip_not_found", "Поездка не найдена")


@protected_endpoint(["POST"])
def places_collection_api(request, actor_id, trip_id):
    parsed_trip = _parse_uuid(trip_id)
    if parsed_trip is None:
        return api_error(404, "trip_not_found", "Поездка не найдена")
    owner_error = _trip_owner_error(actor_id, parsed_trip)
    if owner_error is not None:
        return owner_error

    data = json_object(request)
    if data is None:
        return bad_request()

    try:
        return execute_idempotent_write(
            request,
            actor_id,
            lambda: (201, create_place(actor_id, parsed_trip, data)),
        )
    except TripNotFound:
        return api_error(404, "trip_not_found", "Поездка не найдена")
    except (PlaceValidationError, TimeGapError, TimeAmbiguousError, TimeOffsetError) as exc:
        return _handle_time_or_validation_error(exc)
