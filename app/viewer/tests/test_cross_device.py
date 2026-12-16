from io import StringIO
import json
import uuid

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client, TestCase

from finance.models import Expense
from itinerary.models import Place
from trips.models import Trip

User = get_user_model()


class CrossDeviceSyncTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            email="sync@example.com",
            password="password123",
        )

    def test_trip_with_places_and_expenses_is_visible_from_second_device(self):
        # Device 1 creates trip, place, and expense
        c1 = Client(enforce_csrf_checks=True)
        c1.get("/login/")
        c1.post(
            "/api/v1/auth/login",
            data=json.dumps({"email": "sync@example.com", "password": "password123"}),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=c1.cookies["csrftoken"].value,
        )
        c1.get("/trips/new/")
        csrf1 = c1.cookies["csrftoken"].value

        trip_id = c1.post(
            "/api/v1/trips",
            data=json.dumps(
                {
                    "title": "Лондон",
                    "startDate": "2026-12-10",
                    "endDate": "2026-12-13",
                    "budgetKop": "10000000",
                }
            ),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf1,
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        ).json()["id"]

        c1.post(
            f"/api/v1/trips/{trip_id}/places",
            data=json.dumps(
                {
                    "title": "Британский музей",
                    "date": "2026-12-10",
                    "startTime": "10:00",
                    "endTime": "12:00",
                    "timeZone": "Europe/London",
                }
            ),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf1,
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        )
        c1.post(
            f"/api/v1/trips/{trip_id}/expenses",
            data=json.dumps(
                {"title": "Отель", "amountKop": "4500000", "category": "lodging"}
            ),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf1,
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        )

        # Device 2 logs in independently and sees the same saved plan
        c2 = Client(enforce_csrf_checks=True)
        c2.get("/login/")
        c2.post(
            "/api/v1/auth/login",
            data=json.dumps({"email": "sync@example.com", "password": "password123"}),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=c2.cookies["csrftoken"].value,
        )
        detail = c2.get(f"/api/v1/trips/{trip_id}?viewerTz=Europe/Moscow")
        self.assertEqual(detail.status_code, 200)
        body = detail.json()
        self.assertEqual(body["title"], "Лондон")
        self.assertEqual(len(body["places"]), 1)
        self.assertEqual(len(body["expenses"]), 1)
        self.assertEqual(body["spentKop"], "4500000")
        self.assertEqual(body["remainingKop"], "5500000")

    def test_seed_demo_command_is_idempotent_and_creates_london_fixture(self):
        out = StringIO()
        call_command("seed_demo", password="demo_pass_123", stdout=out)
        traveler = User.objects.get(email="traveler@example.com")
        trip = Trip.objects.get(owner=traveler, title="Лондон")
        Place.objects.filter(trip=trip, title="Гайд-парк").update(title="Старое название")
        Expense.objects.create(trip=trip, title="Лишний расход", amount_kop=1, category="other")

        call_command("seed_demo", password="new_demo_pass_456", stdout=out)

        traveler.refresh_from_db()
        self.assertTrue(traveler.check_password("new_demo_pass_456"))
        self.assertFalse(traveler.check_password("demo_pass_123"))
        self.assertEqual(trip.budget_kop, 10_000_000)
        places = {place.title: place for place in Place.objects.filter(trip=trip)}
        self.assertEqual(
            {
                title: (
                    place.local_date.isoformat(),
                    place.local_start_time.strftime("%H:%M"),
                    place.local_end_time.strftime("%H:%M") if place.local_end_time else None,
                )
                for title, place in places.items()
            },
            {
                "Британский музей": ("2026-12-10", "10:00", "12:00"),
                "Тауэрский мост": ("2026-12-11", "11:00", "12:00"),
                "Гайд-парк": ("2026-12-12", "10:00", None),
            },
        )
        self.assertIsNone(places["Гайд-парк"].end_at_utc)
        self.assertEqual(
            set(Expense.objects.filter(trip=trip).values_list("title", "amount_kop", "category")),
            {
                ("Отель", 4_500_000, "lodging"),
                ("Поездки по городу", 800_000, "transport"),
                ("Питание", 1_200_000, "food"),
            },
        )
        self.assertTrue(User.objects.filter(email="other@example.com").exists())
