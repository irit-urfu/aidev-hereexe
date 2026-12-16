import uuid

from django.db import models
from django.db.models import Q

EXPENSE_CATEGORIES = (
    ("lodging", "проживание"),
    ("food", "питание"),
    ("transport", "транспорт"),
    ("entertainment", "развлечения"),
    ("other", "другое"),
)

MAX_EXPENSE_KOP = 1_000_000_000


class Expense(models.Model):
    """Planned trip expense stored in integer kopecks."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    trip = models.ForeignKey(
        "trips.Trip",
        on_delete=models.CASCADE,
        related_name="expenses",
    )
    title = models.CharField(max_length=200)
    amount_kop = models.BigIntegerField()
    category = models.CharField(max_length=32, choices=EXPENSE_CATEGORIES)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [models.Index(fields=["trip"])]
        constraints = [
            models.CheckConstraint(
                condition=Q(amount_kop__gte=1) & Q(amount_kop__lte=MAX_EXPENSE_KOP),
                name="finance_expense_amount_range",
            )
        ]
