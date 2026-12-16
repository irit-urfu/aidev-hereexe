import uuid

from django.db import models
from django.db.models import Q


class Place(models.Model):
    """Place in a trip itinerary with local IANA timezone, UTC moments, and optional manual position."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    trip = models.ForeignKey(
        "trips.Trip",
        on_delete=models.CASCADE,
        related_name="places",
    )
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True, default="")
    local_date = models.DateField()
    local_start_time = models.TimeField()
    local_end_time = models.TimeField(null=True, blank=True)
    timezone = models.CharField(max_length=64)
    start_offset_minutes = models.IntegerField()
    end_offset_minutes = models.IntegerField(null=True, blank=True)
    start_at_utc = models.DateTimeField()
    end_at_utc = models.DateTimeField(null=True, blank=True)
    position = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        indexes = [models.Index(fields=["trip", "start_at_utc"])]
        constraints = [
            models.UniqueConstraint(
                fields=["trip", "position"],
                condition=Q(position__isnull=False),
                name="itinerary_unique_trip_position",
            )
        ]
