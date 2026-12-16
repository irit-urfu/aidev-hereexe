import re
from uuid import UUID

from django.db.models import Sum

from finance.budget import calculate_budget
from finance.models import EXPENSE_CATEGORIES, MAX_EXPENSE_KOP, Expense
from trips.models import Trip
from trips.services import TripValidationError, parse_budget_kop
from users.access import require_owned_trip

_AMOUNT_RE = re.compile(r"^[1-9][0-9]*$")
_VALID_CATEGORIES = {key for key, _ in EXPENSE_CATEGORIES}


class ExpenseNotFound(Exception):
    pass


def set_trip_budget(actor_id: UUID, trip_id: UUID, payload: dict) -> UUID:
    ref = require_owned_trip(actor_id, trip_id, for_write=True)
    if "budgetKop" not in payload:
        raise TripValidationError(
            {"budgetKop": "Бюджет должен быть неотрицательным числом с точностью до копейки"}
        )
    try:
        budget_kop = parse_budget_kop(payload["budgetKop"])
    except (ValueError, TypeError) as exc:
        raise TripValidationError(
            {"budgetKop": "Бюджет должен быть неотрицательным числом с точностью до копейки"}
        ) from exc

    Trip.objects.filter(pk=ref.id).update(budget_kop=budget_kop)
    return ref.id


def validate_expense_input(payload: dict) -> dict:
    fields: dict[str, str] = {}

    raw_title = payload.get("title")
    title = raw_title.strip() if isinstance(raw_title, str) else ""
    if not title or len(title) > 200:
        fields["title"] = "Введите название от 1 до 200 символов"

    raw_amount = payload.get("amountKop")
    amount_kop = None
    if isinstance(raw_amount, str) and len(raw_amount) <= 10 and _AMOUNT_RE.match(raw_amount):
        parsed = int(raw_amount)
        if 1 <= parsed <= MAX_EXPENSE_KOP:
            amount_kop = parsed
    if amount_kop is None:
        fields["amountKop"] = "Сумма должна быть больше 0 и не больше 10 000 000 ₽"

    category = payload.get("category")
    if not isinstance(category, str) or category not in _VALID_CATEGORIES:
        fields["category"] = "Выберите категорию"

    if fields:
        raise TripValidationError(fields)

    return {
        "title": title,
        "amount_kop": amount_kop,
        "category": category,
    }


def create_expense(actor_id: UUID, trip_id: UUID, payload: dict) -> UUID:
    ref = require_owned_trip(actor_id, trip_id, for_write=True)
    cleaned = validate_expense_input(payload)
    expense = Expense.objects.create(trip_id=ref.id, **cleaned)
    return expense.pk


def update_expense(actor_id: UUID, trip_id: UUID, expense_id: UUID, payload: dict) -> UUID:
    ref = require_owned_trip(actor_id, trip_id, for_write=True)
    expense = Expense.objects.filter(pk=expense_id, trip_id=ref.id).first()
    if expense is None:
        raise ExpenseNotFound
    cleaned = validate_expense_input(payload)
    for field, value in cleaned.items():
        setattr(expense, field, value)
    expense.save()
    return expense.pk


def delete_expense(actor_id: UUID, trip_id: UUID, expense_id: UUID) -> UUID:
    ref = require_owned_trip(actor_id, trip_id, for_write=True)
    expense = Expense.objects.filter(pk=expense_id, trip_id=ref.id).first()
    if expense is None:
        raise ExpenseNotFound
    deleted_id = expense.pk
    expense.delete()
    return deleted_id


def finance_snapshot(trip_id: UUID, budget_kop: int | None) -> dict:
    expenses = list(
        Expense.objects.filter(trip_id=trip_id).order_by("created_at", "id")
    )
    summary = calculate_budget(budget_kop, (e.amount_kop for e in expenses))
    return {
        "expenses": [
            {
                "id": str(e.pk),
                "title": e.title,
                "amountKop": str(e.amount_kop),
                "category": e.category,
            }
            for e in expenses
        ],
        "budgetKop": None if budget_kop is None else str(budget_kop),
        "spentKop": str(summary.spent_kop),
        "remainingKop": None if summary.remaining_kop is None else str(summary.remaining_kop),
        "overKop": None if summary.over_kop is None else str(summary.over_kop),
    }


def list_finance(trip_ids: list[UUID]) -> dict[UUID, int]:
    if not trip_ids:
        return {}
    rows = (
        Expense.objects.filter(trip_id__in=trip_ids)
        .values("trip_id")
        .annotate(total=Sum("amount_kop"))
    )
    return {row["trip_id"]: int(row["total"] or 0) for row in rows}
