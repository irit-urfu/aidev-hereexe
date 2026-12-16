from datetime import date
import re
from uuid import UUID

from django.apps import apps

from finance.budget import validate_budget
from trips.models import Trip
from users.access import require_owned_trip

_KOP_STR_RE = re.compile(r"^(?:0|[1-9][0-9]*)$")


class TripValidationError(Exception):
    def __init__(self, fields: dict[str, str]):
        super().__init__("Validation failed")
        self.fields = fields


def parse_budget_kop(raw_value) -> int | None:
    """Decode canonical JSON budgetKop (null or non-negative integer string) and validate."""
    if raw_value is None:
        return validate_budget(None)
    if isinstance(raw_value, bool) or not isinstance(raw_value, str):
        raise ValueError("invalid budget")
    if not _KOP_STR_RE.match(raw_value):
        raise ValueError("invalid budget")
    return validate_budget(int(raw_value))


def _parse_iso_date(raw_value) -> date | None:
    if not isinstance(raw_value, str):
        return None
    try:
        return date.fromisoformat(raw_value.strip())
    except ValueError:
        return None


def validate_trip_input(payload: dict) -> dict:
    """Validate create/update trip payload and return normalized fields."""
    fields: dict[str, str] = {}

    raw_title = payload.get("title")
    title = raw_title.strip() if isinstance(raw_title, str) else ""
    if not title or len(title) > 100:
        fields["title"] = "Введите название от 1 до 100 символов"

    raw_description = payload.get("description")
    if raw_description is None:
        description = ""
    elif isinstance(raw_description, str):
        description = raw_description
        if len(description) > 5000:
            fields["description"] = "Описание не должно превышать 5000 символов"
    else:
        description = ""
        fields["description"] = "Описание не должно превышать 5000 символов"

    start_date = _parse_iso_date(payload.get("startDate"))
    if start_date is None:
        fields["startDate"] = "Укажите дату начала"

    end_date = _parse_iso_date(payload.get("endDate"))
    if end_date is None:
        fields["endDate"] = "Укажите дату окончания"

    if start_date is not None and end_date is not None and end_date < start_date:
        fields["endDate"] = "Дата окончания не может быть раньше даты начала"

    has_budget = "budgetKop" in payload
    budget_kop = None
    if has_budget:
        try:
            budget_kop = parse_budget_kop(payload["budgetKop"])
        except (ValueError, TypeError):
            fields["budgetKop"] = "Бюджет должен быть неотрицательным числом с точностью до копейки"

    if fields:
        raise TripValidationError(fields)

    result = {
        "title": title,
        "start_date": start_date,
        "end_date": end_date,
        "description": description,
    }
    if has_budget:
        result["budget_kop"] = budget_kop
    return result


def create_trip(actor_id: UUID, payload: dict) -> UUID:
    cleaned = validate_trip_input(payload)
    trip = Trip.objects.create(
        owner_id=actor_id,
        title=cleaned["title"],
        start_date=cleaned["start_date"],
        end_date=cleaned["end_date"],
        description=cleaned["description"],
        budget_kop=cleaned.get("budget_kop"),
    )
    return trip.pk


def update_trip(actor_id: UUID, trip_id: UUID, payload: dict) -> UUID:
    ref = require_owned_trip(actor_id, trip_id, for_write=True)
    cleaned = validate_trip_input(payload)
    trip = Trip.objects.get(pk=ref.id)
    trip.title = cleaned["title"]
    trip.start_date = cleaned["start_date"]
    trip.end_date = cleaned["end_date"]
    trip.description = cleaned["description"]
    if "budget_kop" in cleaned:
        trip.budget_kop = cleaned["budget_kop"]
    trip.save()
    return trip.pk


def delete_trip(actor_id: UUID, trip_id: UUID) -> UUID:
    ref = require_owned_trip(actor_id, trip_id, for_write=True)
    Trip.objects.filter(pk=ref.id).delete()
    return ref.id


def get_period_warnings(
    actor_id: UUID,
    trip_id: UUID,
    raw_start: str | None,
    raw_end: str | None,
) -> list[dict]:
    ref = require_owned_trip(actor_id, trip_id)
    fields: dict[str, str] = {}
    start_date = _parse_iso_date(raw_start)
    if start_date is None:
        fields["startDate"] = "Укажите дату начала"
    end_date = _parse_iso_date(raw_end)
    if end_date is None:
        fields["endDate"] = "Укажите дату окончания"
    if start_date is not None and end_date is not None and end_date < start_date:
        fields["endDate"] = "Дата окончания не может быть раньше даты начала"
    if fields:
        raise TripValidationError(fields)

    if apps.is_installed("itinerary"):
        from itinerary.services import period_warnings

        return period_warnings(ref, start_date, end_date)
    return []
