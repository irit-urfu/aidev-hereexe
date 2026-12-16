from dataclasses import dataclass
from datetime import date
from uuid import UUID

from django.db.models import QuerySet
from django.http import HttpRequest


class AuthenticationRequired(Exception):
    pass


class TripNotFound(Exception):
    pass


@dataclass(frozen=True)
class TripRef:
    id: UUID
    owner_id: UUID
    start_date: date
    end_date: date
    manual_order: bool


def require_actor(request: HttpRequest) -> UUID:
    if not request.user.is_authenticated:
        raise AuthenticationRequired
    return request.user.pk


def owned_trip_queryset(queryset: QuerySet, actor_id: UUID, trip_id: UUID) -> QuerySet:
    return queryset.filter(pk=trip_id, owner_id=actor_id)


def require_owned_trip(actor_id: UUID, trip_id: UUID, for_write: bool = False) -> TripRef:
    from trips.models import Trip

    qs = owned_trip_queryset(Trip.objects, actor_id, trip_id)
    if for_write:
        qs = qs.select_for_update()
    trip = qs.values("id", "owner_id", "start_date", "end_date", "manual_order").first()
    if trip is None:
        raise TripNotFound
    return TripRef(
        id=trip["id"],
        owner_id=trip["owner_id"],
        start_date=trip["start_date"],
        end_date=trip["end_date"],
        manual_order=trip["manual_order"],
    )
