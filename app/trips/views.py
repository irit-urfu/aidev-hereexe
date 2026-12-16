from uuid import UUID

from django.http import Http404, JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from config.api import (
    api_error,
    bad_request,
    execute_idempotent_write,
    json_object,
    protected_endpoint,
)
from trips.models import Trip
from trips.services import (
    TripValidationError,
    create_trip,
    delete_trip,
    get_period_warnings,
    update_trip,
)
from users.access import AuthenticationRequired, TripNotFound, require_actor, require_owned_trip


def _parse_trip_uuid(raw_id: str) -> UUID | None:
    try:
        return UUID(raw_id)
    except (ValueError, TypeError):
        return None


def _format_budget_rub(budget_kop: int | None) -> str:
    if budget_kop is None:
        return ""
    whole, frac = divmod(budget_kop, 100)
    return f"{whole},{frac:02d}"


@require_GET
@never_cache
def trip_create_page(request):
    try:
        require_actor(request)
    except AuthenticationRequired:
        return redirect("login-page")
    return render(
        request,
        "trips/trip_form.html",
        {
            "page_title": "Новая поездка",
            "mode": "create",
            "cancel_url": "/trips/",
            "submit_url": "/api/v1/trips",
            "submit_method": "POST",
        },
    )


@require_GET
@never_cache
def trip_edit_page(request, trip_id):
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
        "trips/trip_form.html",
        {
            "page_title": "Редактирование поездки",
            "mode": "edit",
            "trip": trip,
            "budget_rub": _format_budget_rub(trip.budget_kop_int),
            "cancel_url": f"/trips/{trip.pk}/",
            "submit_url": f"/api/v1/trips/{trip.pk}",
            "submit_method": "PATCH",
            "warnings_url": f"/api/v1/trips/{trip.pk}/period-warnings",
        },
    )


@protected_endpoint(["GET"])
def trip_period_warnings(request, actor_id, trip_id):
    parsed_id = _parse_trip_uuid(trip_id)
    if parsed_id is None:
        return api_error(404, "trip_not_found", "Поездка не найдена")
    try:
        warnings = get_period_warnings(
            actor_id,
            parsed_id,
            request.GET.get("startDate"),
            request.GET.get("endDate"),
        )
    except TripNotFound:
        return api_error(404, "trip_not_found", "Поездка не найдена")
    except TripValidationError as exc:
        return api_error(422, "validation", "Проверьте заполнение полей", fields=exc.fields)
    return JsonResponse({"warnings": warnings}, status=200)


@protected_endpoint(["PATCH", "DELETE"])
def trip_item_api(request, actor_id, trip_id):
    parsed_id = _parse_trip_uuid(trip_id)
    if parsed_id is None:
        return api_error(404, "trip_not_found", "Поездка не найдена")

    if request.method == "DELETE":
        try:
            return execute_idempotent_write(
                request,
                actor_id,
                lambda: (200, delete_trip(actor_id, parsed_id)),
            )
        except TripNotFound:
            return api_error(404, "trip_not_found", "Поездка не найдена")

    try:
        require_owned_trip(actor_id, parsed_id)
    except TripNotFound:
        return api_error(404, "trip_not_found", "Поездка не найдена")

    data = json_object(request)
    if data is None:
        return bad_request()

    try:
        return execute_idempotent_write(
            request,
            actor_id,
            lambda: (200, update_trip(actor_id, parsed_id, data)),
        )
    except TripNotFound:
        return api_error(404, "trip_not_found", "Поездка не найдена")
    except TripValidationError as exc:
        return api_error(422, "validation", "Проверьте заполнение полей", fields=exc.fields)


@protected_endpoint(["GET", "POST"])
def trips_collection(request, actor_id):
    if request.method == "GET":
        from viewer.views import handle_trips_list

        return handle_trips_list(request, actor_id)

    data = json_object(request)
    if data is None:
        return bad_request()

    try:
        return execute_idempotent_write(
            request,
            actor_id,
            lambda: (201, create_trip(actor_id, data)),
        )
    except TripValidationError as exc:
        return api_error(
            422,
            "validation",
            "Проверьте заполнение полей",
            fields=exc.fields,
        )
