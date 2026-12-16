import uuid

from django.conf import settings
from django.db import models
from django.db.models import F, Func, Q


class UnboundedDecimalField(models.Field):
    def db_type(self, connection):
        return "numeric"

    def get_internal_type(self):
        return "DecimalField"

    def get_prep_value(self, value):
        return None if value is None else int(value)


class Trip(models.Model):
    """User-owned trip with calendar dates, optional description, and optional budget in kopecks."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="trips",
    )
    title = models.CharField(max_length=100)
    start_date = models.DateField()
    end_date = models.DateField()
    description = models.TextField(blank=True, default="")
    budget_kop = UnboundedDecimalField(
        null=True,
        blank=True,
    )
    manual_order = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["owner", "start_date"])]
        constraints = [
            models.CheckConstraint(
                condition=Q(end_date__gte=F("start_date")),
                name="trips_end_gte_start",
            ),
            models.CheckConstraint(
                condition=Q(budget_kop__isnull=True) | Q(budget_kop__gte=0),
                name="trips_budget_non_negative",
            ),
            models.CheckConstraint(
                condition=Q(budget_kop__isnull=True)
                | Q(budget_kop=Func(F("budget_kop"), function="TRUNC")),
                name="trips_budget_integer",
            ),
        ]

    @property
    def budget_kop_int(self) -> int | None:
        return None if self.budget_kop is None else int(self.budget_kop)
