from datetime import date, time
import os
import secrets
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction

from finance.models import Expense
from itinerary.models import Place
from itinerary.timezone_utils import resolve_local_datetime
from trips.models import Trip

User = get_user_model()


class Command(BaseCommand):
    help = "Seed demo data for Let's Go presentation (London trip with 3 places and 3 expenses)."

    def add_arguments(self, parser):
        parser.add_argument(
            "--password",
            default=os.environ.get("LETSGO_DEMO_PASSWORD", ""),
            help="Password for demo accounts (generated randomly if omitted).",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        password = options["password"] or secrets.token_urlsafe(12)
        traveler, _ = User.objects.get_or_create(email="traveler@example.com")
        traveler.set_password(password)
        traveler.save(update_fields=["password"])

        other, _ = User.objects.get_or_create(email="other@example.com")
        other.set_password(password)
        other.save(update_fields=["password"])

        trip, _ = Trip.objects.update_or_create(
            owner=traveler,
            title="Лондон",
            start_date=date(2026, 12, 10),
            end_date=date(2026, 12, 13),
            defaults={
                "description": "Музеи и прогулки по городу",
                "budget_kop": 10_000_000,
                "manual_order": False,
            },
        )
        trip.places.all().delete()
        trip.expenses.all().delete()

        london_tz = ZoneInfo("Europe/London")
        places_spec = [
            ("Британский музей", date(2026, 12, 10), time(10, 0), time(12, 0)),
            ("Тауэрский мост", date(2026, 12, 11), time(11, 0), time(12, 0)),
            ("Гайд-парк", date(2026, 12, 12), time(10, 0), None),
        ]
        for title, d, st, et in places_spec:
            s_utc, s_off = resolve_local_datetime(d, st, london_tz, "startOffsetMinutes")
            e_utc, e_off = (
                resolve_local_datetime(d, et, london_tz, "endOffsetMinutes")
                if et is not None
                else (None, None)
            )
            Place.objects.create(
                trip=trip,
                title=title,
                local_date=d,
                local_start_time=st,
                local_end_time=et,
                timezone="Europe/London",
                start_offset_minutes=s_off,
                end_offset_minutes=e_off,
                start_at_utc=s_utc,
                end_at_utc=e_utc,
            )

        for title, amount_kop, category in [
            ("Отель", 4_500_000, "lodging"),
            ("Поездки по городу", 800_000, "transport"),
            ("Питание", 1_200_000, "food"),
        ]:
            Expense.objects.create(
                trip=trip,
                title=title,
                amount_kop=amount_kop,
                category=category,
            )

        Trip.objects.get_or_create(
            owner=other,
            title="Чужая поездка",
            start_date=date(2026, 12, 10),
            end_date=date(2026, 12, 11),
        )

        self.stdout.write(
            "Demo data reset: traveler@example.com / other@example.com "
            f"(password: {password})."
        )
