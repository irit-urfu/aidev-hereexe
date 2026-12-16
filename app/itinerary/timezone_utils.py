from datetime import date, datetime, time, timezone
from zoneinfo import ZoneInfo


class TimeGapError(Exception):
    def __init__(self, field: str):
        super().__init__("Non-existent local time")
        self.field = field


class TimeAmbiguousError(Exception):
    def __init__(self, field: str, options: list[dict]):
        super().__init__("Ambiguous local time")
        self.field = field
        self.options = options


class TimeOffsetError(Exception):
    def __init__(self, field: str):
        super().__init__("Offset does not match local time")
        self.field = field


def _format_option(utc_dt: datetime, offset_min: int, viewer_tz: ZoneInfo | None) -> dict:
    item = {"offsetMinutes": offset_min}
    if viewer_tz is not None:
        local_viewer = utc_dt.astimezone(viewer_tz)
        item["userDate"] = local_viewer.date().isoformat()
        item["userTime"] = local_viewer.strftime("%H:%M")
    return item


def resolve_local_datetime(
    local_date: date,
    local_time: time,
    tz: ZoneInfo,
    field: str,
    chosen_offset_minutes: int | None = None,
    viewer_tz: ZoneInfo | None = None,
) -> tuple[datetime, int]:
    """Resolve local date+time in IANA tz to (utc_dt, offset_minutes), handling DST gap/fold."""
    dt0 = datetime.combine(local_date, local_time, tzinfo=tz).replace(fold=0)
    dt1 = datetime.combine(local_date, local_time, tzinfo=tz).replace(fold=1)
    utc0 = dt0.astimezone(timezone.utc)
    utc1 = dt1.astimezone(timezone.utc)

    back0 = utc0.astimezone(tz).replace(tzinfo=None)
    back1 = utc1.astimezone(tz).replace(tzinfo=None)
    naive = datetime.combine(local_date, local_time)

    if back0 != naive and back1 != naive:
        raise TimeGapError(field)

    off0 = int(dt0.utcoffset().total_seconds() // 60)
    off1 = int(dt1.utcoffset().total_seconds() // 60)

    if utc0 != utc1:
        options = [
            _format_option(utc0, off0, viewer_tz),
            _format_option(utc1, off1, viewer_tz),
        ]
        if chosen_offset_minutes is None:
            raise TimeAmbiguousError(field, options)
        if chosen_offset_minutes == off0:
            return utc0, off0
        if chosen_offset_minutes == off1:
            return utc1, off1
        raise TimeAmbiguousError(field, options)

    if chosen_offset_minutes is not None and chosen_offset_minutes != off0:
        raise TimeOffsetError(field)
    return utc0, off0


def build_visit_view(
    start_at_utc: datetime,
    end_at_utc: datetime | None,
    start_offset_minutes: int,
    end_offset_minutes: int | None,
    viewer_tz: ZoneInfo,
) -> dict:
    user_start = start_at_utc.astimezone(viewer_tz)
    user_end = end_at_utc.astimezone(viewer_tz) if end_at_utc is not None else None
    return {
        "userStartDate": user_start.date().isoformat(),
        "userStartTime": user_start.strftime("%H:%M"),
        "userEndDate": user_end.date().isoformat() if user_end is not None else None,
        "userEndTime": user_end.strftime("%H:%M") if user_end is not None else None,
        "viewerTz": viewer_tz.key,
        "startOffsetMinutes": start_offset_minutes,
        "endOffsetMinutes": end_offset_minutes,
    }
