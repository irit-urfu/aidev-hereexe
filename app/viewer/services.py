from contextlib import contextmanager
from datetime import datetime
from uuid import UUID
from zoneinfo import ZoneInfo

from django.apps import apps
from django.db import connection, transaction

from finance.budget import calculate_budget
from finance.services import finance_snapshot, list_finance
from trips.models import Trip
from users.access import require_owned_trip


def compute_trip_status(start_date, end_date, today) -> str:
    if end_date < today:
        return "completed"
    if start_date <= today <= end_date:
        return "current"
    return "upcoming"


def _kop_str(value: int | None) -> str | None:
    return None if value is None else str(value)


def _russian_title_key(title: str) -> str:
    return title.casefold().replace("ё", "е")


def _trip_list_sort_key(item: dict):
    status_group = 1 if item["status"] == "completed" else 0
    date_order = (
        -item["_start_date"].toordinal()
        if status_group == 1
        else item["_start_date"].toordinal()
    )
    return (status_group, date_order, _russian_title_key(item["title"]), item["id"])


def list_trips(actor_id: UUID, viewer_tz: ZoneInfo) -> list[dict]:
    with _consistent_read():
        today = datetime.now(viewer_tz).date()
        trips = list(
            Trip.objects.filter(owner_id=actor_id).values(
                "id",
                "title",
                "start_date",
                "end_date",
                "budget_kop",
            )
        )
        spent_by_trip = list_finance([row["id"] for row in trips])
    items = []
    for row in trips:
        budget_kop = None if row["budget_kop"] is None else int(row["budget_kop"])
        spent_kop = spent_by_trip.get(row["id"], 0)
        items.append(
            {
                "id": str(row["id"]),
                "title": row["title"],
                "startDate": row["start_date"].isoformat(),
                "endDate": row["end_date"].isoformat(),
                "status": compute_trip_status(row["start_date"], row["end_date"], today),
                "budgetKop": _kop_str(budget_kop),
                "spentKop": str(spent_kop),
                "_start_date": row["start_date"],
            }
        )
    items.sort(key=_trip_list_sort_key)
    for item in items:
        item.pop("_start_date", None)
    return items


@contextmanager
def _consistent_read():
    if connection.in_atomic_block:
        yield
        return
    with transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        yield


def trip_detail(actor_id: UUID, trip_id: UUID, viewer_tz: ZoneInfo) -> dict:
    with _consistent_read():
        ref = require_owned_trip(actor_id, trip_id)
        trip = Trip.objects.get(pk=ref.id)
        today = datetime.now(viewer_tz).date()
        budget_kop = trip.budget_kop_int
        snap = finance_snapshot(trip.pk, budget_kop)
        places = []
        if apps.is_installed("itinerary"):
            from itinerary.services import ordered_places

            places = ordered_places(ref, viewer_tz)
        return {
            "id": str(trip.pk),
            "title": trip.title,
            "startDate": trip.start_date.isoformat(),
            "endDate": trip.end_date.isoformat(),
            "status": compute_trip_status(trip.start_date, trip.end_date, today),
            "budgetKop": snap["budgetKop"],
            "spentKop": snap["spentKop"],
            "remainingKop": snap["remainingKop"],
            "overKop": snap["overKop"],
            "description": trip.description,
            "manualOrder": bool(trip.manual_order),
            "places": places,
            "expenses": snap["expenses"],
        }
