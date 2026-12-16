from uuid import UUID

from django.http import Http404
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
from finance.models import EXPENSE_CATEGORIES, Expense
from finance.services import (
    ExpenseNotFound,
    create_expense,
    delete_expense,
    finance_snapshot,
    set_trip_budget,
    update_expense,
)
from trips.models import Trip
from trips.services import TripValidationError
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


def _format_rubles_input(kop: int | None) -> str:
    if kop is None:
        return ""
    whole, frac = divmod(kop, 100)
    return f"{whole},{frac:02d}"


@require_GET
@never_cache
def trip_budget_page(request, trip_id):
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
    snap = finance_snapshot(trip.pk, trip.budget_kop_int)
    return render(
        request,
        "finance/budget_form.html",
        {
            "trip": trip,
            "budget_rub": _format_rubles_input(trip.budget_kop_int),
            "spent_kop": snap["spentKop"],
            "cancel_url": f"/trips/{trip.pk}/",
            "submit_url": f"/api/v1/trips/{trip.pk}/budget",
        },
    )


@protected_endpoint(["PUT"])
def trip_budget_api(request, actor_id, trip_id):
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
            lambda: (200, set_trip_budget(actor_id, parsed_trip, data)),
        )
    except TripNotFound:
        return api_error(404, "trip_not_found", "Поездка не найдена")
    except TripValidationError as exc:
        return api_error(422, "validation", "Проверьте заполнение полей", fields=exc.fields)


@require_GET
@never_cache
def expense_create_page(request, trip_id):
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
    snap = finance_snapshot(trip.pk, trip.budget_kop_int)
    return render(
        request,
        "finance/expense_form.html",
        {
            "page_title": "Добавить расход",
            "categories": EXPENSE_CATEGORIES,
            "budget_kop": "" if trip.budget_kop_int is None else str(trip.budget_kop_int),
            "spent_kop": snap["spentKop"],
            "original_amount_kop": "0",
            "cancel_url": f"/trips/{parsed_trip}/",
            "submit_url": f"/api/v1/trips/{parsed_trip}/expenses",
            "submit_method": "POST",
        },
    )


@require_GET
@never_cache
def expense_edit_page(request, trip_id, expense_id):
    try:
        actor_id = require_actor(request)
    except AuthenticationRequired:
        return redirect("login-page")

    parsed_trip = _parse_uuid(trip_id)
    parsed_expense = _parse_uuid(expense_id)
    if parsed_trip is None or parsed_expense is None:
        raise Http404("Расход не найден")

    try:
        require_owned_trip(actor_id, parsed_trip)
    except TripNotFound as exc:
        raise Http404("Поездка не найдена") from exc

    expense = Expense.objects.filter(pk=parsed_expense, trip_id=parsed_trip).first()
    if expense is None:
        raise Http404("Расход не найден")

    trip = Trip.objects.get(pk=parsed_trip)
    snap = finance_snapshot(trip.pk, trip.budget_kop_int)
    return render(
        request,
        "finance/expense_form.html",
        {
            "page_title": "Редактировать расход",
            "expense": expense,
            "amount_rub": _format_rubles_input(expense.amount_kop),
            "categories": EXPENSE_CATEGORIES,
            "budget_kop": "" if trip.budget_kop_int is None else str(trip.budget_kop_int),
            "spent_kop": snap["spentKop"],
            "original_amount_kop": str(expense.amount_kop),
            "cancel_url": f"/trips/{parsed_trip}/",
            "submit_url": f"/api/v1/trips/{parsed_trip}/expenses/{expense.pk}",
            "submit_method": "PATCH",
        },
    )


@protected_endpoint(["POST"])
def expenses_collection_api(request, actor_id, trip_id):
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
            lambda: (201, create_expense(actor_id, parsed_trip, data)),
        )
    except TripNotFound:
        return api_error(404, "trip_not_found", "Поездка не найдена")
    except TripValidationError as exc:
        return api_error(422, "validation", "Проверьте заполнение полей", fields=exc.fields)


@protected_endpoint(["PATCH", "DELETE"])
def expense_item_api(request, actor_id, trip_id, expense_id):
    parsed_trip = _parse_uuid(trip_id)
    if parsed_trip is None:
        return api_error(404, "trip_not_found", "Поездка не найдена")
    owner_error = _trip_owner_error(actor_id, parsed_trip)
    if owner_error is not None:
        return owner_error
    parsed_expense = _parse_uuid(expense_id)
    if parsed_expense is None:
        return api_error(404, "expense_not_found", "Расход не найден")

    if request.method == "DELETE":
        try:
            return execute_idempotent_write(
                request,
                actor_id,
                lambda: (200, delete_expense(actor_id, parsed_trip, parsed_expense)),
            )
        except TripNotFound:
            return api_error(404, "trip_not_found", "Поездка не найдена")
        except ExpenseNotFound:
            return api_error(404, "expense_not_found", "Расход не найден")

    data = json_object(request)
    if data is None:
        return bad_request()

    try:
        return execute_idempotent_write(
            request,
            actor_id,
            lambda: (200, update_expense(actor_id, parsed_trip, parsed_expense, data)),
        )
    except TripNotFound:
        return api_error(404, "trip_not_found", "Поездка не найдена")
    except ExpenseNotFound:
        return api_error(404, "expense_not_found", "Расход не найден")
    except TripValidationError as exc:
        return api_error(422, "validation", "Проверьте заполнение полей", fields=exc.fields)
