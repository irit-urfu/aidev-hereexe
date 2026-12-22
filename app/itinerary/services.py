from datetime import date, time
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.db.models import Max

from itinerary.models import Place
from itinerary.timezone_utils import (
    TimeAmbiguousError,
    TimeGapError,
    TimeOffsetError,
    build_visit_view,
    resolve_local_datetime,
)
from trips.models import Trip
from users.access import require_owned_trip


class PlaceNotFound(Exception):
    pass


class PlaceValidationError(Exception):
    def __init__(self, fields: dict[str, str]):
        super().__init__("Validation failed")
        self.fields = fields


def _parse_iso_date(raw_value) -> date | None:
    if not isinstance(raw_value, str):
        return None
    try:
        return date.fromisoformat(raw_value.strip())
    except ValueError:
        return None


def _parse_hhmm(raw_value) -> time | None:
    if not isinstance(raw_value, str):
        return None
    stripped = raw_value.strip()
    if len(stripped) != 5 or stripped[2] != ":":
        return None
    try:
        return time.fromisoformat(stripped)
    except ValueError:
        return None


def _parse_tz(raw_value) -> ZoneInfo | None:
    if not isinstance(raw_value, str) or not raw_value.strip():
        return None
    try:
        return ZoneInfo(raw_value.strip())
    except (ZoneInfoNotFoundError, ValueError):
        return None


def _parse_offset(raw_value):
    if raw_value is None:
        return None
    if isinstance(raw_value, bool) or not isinstance(raw_value, int):
        raise ValueError("invalid offset")
    return raw_value


def validate_place_input(payload: dict, viewer_tz: ZoneInfo | None = None) -> dict:
    fields: dict[str, str] = {}

    raw_title = payload.get("title")
    title = raw_title.strip() if isinstance(raw_title, str) else ""
    if not title or len(title) > 200:
        fields["title"] = "Введите название от 1 до 200 символов"

    raw_desc = payload.get("description")
    if raw_desc is None:
        description = ""
    elif isinstance(raw_desc, str):
        description = raw_desc
        if len(description) > 5000:
            fields["description"] = "Описание не должно превышать 5000 символов"
    else:
        description = ""
        fields["description"] = "Описание не должно превышать 5000 символов"

    local_date = _parse_iso_date(payload.get("date"))
    if local_date is None:
        fields["date"] = "Укажите дату посещения"

    local_start = _parse_hhmm(payload.get("startTime"))
    if local_start is None:
        fields["startTime"] = "Укажите время начала"

    raw_end = payload.get("endTime")
    local_end = None
    if raw_end is not None and raw_end != "":
        local_end = _parse_hhmm(raw_end)
        if local_end is None:
            fields["endTime"] = "Укажите корректное время окончания"

    tz = _parse_tz(payload.get("timeZone"))
    if tz is None:
        fields["timeZone"] = "Выберите часовой пояс"

    try:
        start_offset_in = _parse_offset(payload.get("startOffsetMinutes"))
    except ValueError:
        start_offset_in = None
        fields["startOffsetMinutes"] = "Некорректное смещение времени"

    try:
        end_offset_in = _parse_offset(payload.get("endOffsetMinutes"))
    except ValueError:
        end_offset_in = None
        fields["endOffsetMinutes"] = "Некорректное смещение времени"

    if local_start is not None and local_end is not None and local_end <= local_start:
        fields["endTime"] = "Окончание должно быть позже начала в пределах одной даты"

    if fields:
        raise PlaceValidationError(fields)

    start_utc, start_offset = resolve_local_datetime(
        local_date,
        local_start,
        tz,
        field="startOffsetMinutes",
        chosen_offset_minutes=start_offset_in,
        viewer_tz=viewer_tz,
    )

    end_utc = None
    end_offset = None
    if local_end is not None:
        end_utc, end_offset = resolve_local_datetime(
            local_date,
            local_end,
            tz,
            field="endOffsetMinutes",
            chosen_offset_minutes=end_offset_in,
            viewer_tz=viewer_tz,
        )
        if end_utc <= start_utc:
            raise PlaceValidationError(
                {"endTime": "Окончание должно быть позже начала в пределах одной даты"}
            )

    return {
        "title": title,
        "description": description,
        "local_date": local_date,
        "local_start_time": local_start,
        "local_end_time": local_end,
        "timezone": tz.key,
        "start_offset_minutes": start_offset,
        "end_offset_minutes": end_offset,
        "start_at_utc": start_utc,
        "end_at_utc": end_utc,
    }


def _intervals_overlap(s1, e1, s2, e2) -> bool:
    if e1 is None and e2 is None:
        return s1 == s2
    if e1 is None:
        return s2 < s1 < e2
    if e2 is None:
        return s1 < s2 < e1
    return s1 < e2 and s2 < e1


def compute_place_warnings(
    trip_ref,
    local_date: date,
    start_at_utc,
    end_at_utc,
    existing_places,
    exclude_place_id: UUID | None = None,
) -> list[dict]:
    warnings: list[dict] = []
    if local_date < trip_ref.start_date or local_date > trip_ref.end_date:
        warnings.append({"code": "outside_period"})

    for other in existing_places:
        if exclude_place_id is not None and other.pk == exclude_place_id:
            continue
        if _intervals_overlap(start_at_utc, end_at_utc, other.start_at_utc, other.end_at_utc):
            warnings.append(
                {
                    "code": "overlap",
                    "placeId": str(other.pk),
                    "placeTitle": other.title,
                }
            )
    return warnings


def period_warnings(trip_ref, start_date: date, end_date: date) -> list[dict]:
    places = Place.objects.filter(trip_id=trip_ref.id).order_by("start_at_utc", "id")
    return [
        {"code": "outside_period", "placeId": str(place.pk)}
        for place in places
        if place.local_date < start_date or place.local_date > end_date
    ]


def _russian_title_key(title: str) -> str:
    return title.casefold().replace("ё", "е")


def _sort_places(places: list[Place], manual_order: bool) -> None:
    if manual_order:
        places.sort(
            key=lambda p: (
                p.position is None,
                p.position or 0,
                p.start_at_utc,
                _russian_title_key(p.title),
                str(p.pk),
            )
        )
    else:
        places.sort(key=lambda p: (p.start_at_utc, _russian_title_key(p.title), str(p.pk)))


def ordered_places(trip_ref, viewer_tz: ZoneInfo) -> list[dict]:
    places = list(Place.objects.filter(trip_id=trip_ref.id))
    _sort_places(places, trip_ref.manual_order)

    result: list[dict] = []
    for place in places:
        warnings = compute_place_warnings(
            trip_ref,
            place.local_date,
            place.start_at_utc,
            place.end_at_utc,
            places,
            exclude_place_id=place.pk,
        )
        result.append(
            {
                "id": str(place.pk),
                "title": place.title,
                "description": place.description,
                "date": place.local_date.isoformat(),
                "startTime": place.local_start_time.strftime("%H:%M"),
                "endTime": (
                    place.local_end_time.strftime("%H:%M")
                    if place.local_end_time is not None
                    else None
                ),
                "timeZone": place.timezone,
                "startOffsetMinutes": place.start_offset_minutes,
                "endOffsetMinutes": place.end_offset_minutes,
                "visit": build_visit_view(
                    place.start_at_utc,
                    place.end_at_utc,
                    place.start_offset_minutes,
                    place.end_offset_minutes,
                    viewer_tz,
                ),
                "warnings": warnings,
            }
        )
    return result


def preview_place(
    actor_id: UUID,
    trip_id: UUID,
    viewer_tz: ZoneInfo,
    payload: dict,
    place_id: UUID | None = None,
) -> dict:
    ref = require_owned_trip(actor_id, trip_id)
    if place_id is not None and not Place.objects.filter(pk=place_id, trip_id=ref.id).exists():
        raise PlaceNotFound
    cleaned = validate_place_input(payload, viewer_tz=viewer_tz)
    existing = list(Place.objects.filter(trip_id=ref.id))
    warnings = compute_place_warnings(
        ref,
        cleaned["local_date"],
        cleaned["start_at_utc"],
        cleaned["end_at_utc"],
        existing,
        exclude_place_id=place_id,
    )
    visit = build_visit_view(
        cleaned["start_at_utc"],
        cleaned["end_at_utc"],
        cleaned["start_offset_minutes"],
        cleaned["end_offset_minutes"],
        viewer_tz,
    )
    return {"visit": visit, "warnings": warnings}


def create_place(actor_id: UUID, trip_id: UUID, payload: dict) -> UUID:
    ref = require_owned_trip(actor_id, trip_id, for_write=True)
    cleaned = validate_place_input(payload)
    position = None
    if ref.manual_order:
        max_pos = (
            Place.objects.filter(trip_id=ref.id).aggregate(m=Max("position"))["m"] or 0
        )
        position = max_pos + 1
    place = Place.objects.create(
        trip_id=ref.id,
        position=position,
        **cleaned,
    )
    return place.pk


def update_place(actor_id: UUID, trip_id: UUID, place_id: UUID, payload: dict) -> UUID:
    ref = require_owned_trip(actor_id, trip_id, for_write=True)
    place = Place.objects.filter(pk=place_id, trip_id=ref.id).first()
    if place is None:
        raise PlaceNotFound
    cleaned = validate_place_input(payload)
    for field, value in cleaned.items():
        setattr(place, field, value)
    place.save()
    return place.pk


def delete_place(actor_id: UUID, trip_id: UUID, place_id: UUID) -> UUID:
    ref = require_owned_trip(actor_id, trip_id, for_write=True)
    place = Place.objects.filter(pk=place_id, trip_id=ref.id).first()
    if place is None:
        raise PlaceNotFound
    deleted_id = place.pk
    place.delete()
    return deleted_id


def move_place(actor_id: UUID, trip_id: UUID, place_id: UUID, direction: str) -> UUID:
    if direction not in ("up", "down"):
        raise PlaceValidationError({"direction": "Укажите направление up или down"})

    ref = require_owned_trip(actor_id, trip_id, for_write=True)
    places = list(Place.objects.select_for_update().filter(trip_id=ref.id))
    _sort_places(places, ref.manual_order)

    idx = next((i for i, p in enumerate(places) if p.pk == place_id), None)
    if idx is None:
        raise PlaceNotFound

    target_idx = idx - 1 if direction == "up" else idx + 1
    if 0 <= target_idx < len(places):
        places[idx], places[target_idx] = places[target_idx], places[idx]

    if not ref.manual_order:
        Trip.objects.filter(pk=ref.id).update(manual_order=True)

    # Clear positions first to avoid partial unique constraint conflicts during swap
    Place.objects.filter(trip_id=ref.id).update(position=None)
    for pos, p in enumerate(places, start=1):
        p.position = pos
        p.save(update_fields=["position"])
    return place_id


def reset_places_order(actor_id: UUID, trip_id: UUID) -> UUID:
    ref = require_owned_trip(actor_id, trip_id, for_write=True)
    list(Place.objects.select_for_update().filter(trip_id=ref.id).order_by("id"))
    Trip.objects.filter(pk=ref.id).update(manual_order=False)
    Place.objects.filter(trip_id=ref.id).update(position=None)
    return ref.id
