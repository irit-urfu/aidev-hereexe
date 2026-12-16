from datetime import date, datetime, time, timezone
import json
from pathlib import Path
import threading
import uuid
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import close_old_connections
from django.test import Client, SimpleTestCase, TestCase, TransactionTestCase
from zoneinfo import ZoneInfo

from finance.models import Expense
from finance.services import finance_snapshot
from itinerary.models import Place
from trips.models import Trip
from viewer.services import trip_detail

User = get_user_model()


class RequirementsTests(SimpleTestCase):
    def test_windows_timezone_database_is_declared(self):
        requirements = (Path(__file__).resolve().parents[3] / "requirements.txt").read_text(
            encoding="utf-8"
        )
        self.assertIn("tzdata==", requirements)


class ApiRegressionTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            email="regression-owner@example.com",
            password="password123",
        )
        self.other = User.objects.create_user(
            email="regression-other@example.com",
            password="password123",
        )
        self.trip = Trip.objects.create(
            owner=self.owner,
            title="Лондон",
            start_date=date(2026, 12, 10),
            end_date=date(2026, 12, 13),
            budget_kop=10_000,
        )
        self.place = Place.objects.create(
            trip=self.trip,
            title="Музей",
            local_date=date(2026, 12, 10),
            local_start_time=time(10, 0),
            timezone="Europe/London",
            start_offset_minutes=0,
            start_at_utc=datetime(2026, 12, 10, 10, 0, tzinfo=timezone.utc),
        )
        self.expense = Expense.objects.create(
            trip=self.trip,
            title="Отель",
            amount_kop=100,
            category="lodging",
        )

    def _client(self, user):
        client = Client(enforce_csrf_checks=True)
        client.force_login(user)
        client.get("/trips/new/")
        return client, client.cookies["csrftoken"].value

    def _write(self, client, csrf, method, path, payload):
        return getattr(client, method)(
            path,
            data=payload if isinstance(payload, str) else json.dumps(payload),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf,
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        )

    def test_budget_has_no_hidden_38_digit_limit(self):
        client, csrf = self._client(self.owner)
        budget = "1" + "0" * 38
        response = self._write(
            client,
            csrf,
            "post",
            "/api/v1/trips",
            {
                "title": "Точный бюджет",
                "startDate": "2026-12-10",
                "endDate": "2026-12-13",
                "budgetKop": budget,
            },
        )
        self.assertEqual(response.status_code, 201)
        trip_id = response.json()["id"]
        detail = client.get(f"/api/v1/trips/{trip_id}?viewerTz=Europe/Moscow")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.json()["budgetKop"], budget)

        updated = self._write(
            client,
            csrf,
            "put",
            f"/api/v1/trips/{self.trip.pk}/budget",
            {"budgetKop": budget},
        )
        self.assertEqual(updated.status_code, 200)
        self.trip.refresh_from_db()
        self.assertEqual(self.trip.budget_kop_int, int(budget))

    def test_owner_check_precedes_malformed_payload(self):
        client, csrf = self._client(self.other)
        paths = [
            ("patch", f"/api/v1/trips/{self.trip.pk}"),
            ("put", f"/api/v1/trips/{self.trip.pk}/budget"),
            ("post", f"/api/v1/trips/{self.trip.pk}/places"),
            ("post", f"/api/v1/trips/{self.trip.pk}/places/preview?viewerTz=Europe/Moscow"),
            ("patch", f"/api/v1/trips/{self.trip.pk}/places/{self.place.pk}"),
            ("post", f"/api/v1/trips/{self.trip.pk}/places/{self.place.pk}/move"),
            ("post", f"/api/v1/trips/{self.trip.pk}/expenses"),
            ("patch", f"/api/v1/trips/{self.trip.pk}/expenses/{self.expense.pk}"),
        ]
        for method, path in paths:
            with self.subTest(method=method, path=path):
                response = self._write(client, csrf, method, path, "{")
                self.assertEqual(response.status_code, 404)
                self.assertEqual(response.json()["error"]["code"], "trip_not_found")

    def test_normal_time_rejects_mismatched_offset(self):
        client, csrf = self._client(self.owner)
        response = self._write(
            client,
            csrf,
            "post",
            f"/api/v1/trips/{self.trip.pk}/places/preview?viewerTz=Europe/Moscow",
            {
                "title": "Музей",
                "date": "2026-12-10",
                "startTime": "10:00",
                "timeZone": "Europe/London",
                "startOffsetMinutes": 60,
            },
        )
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["error"]["code"], "validation")
        self.assertIn("startOffsetMinutes", response.json()["error"]["fields"])

    def test_place_end_time_uses_exact_design_message(self):
        client, csrf = self._client(self.owner)
        response = self._write(
            client,
            csrf,
            "post",
            f"/api/v1/trips/{self.trip.pk}/places/preview?viewerTz=Europe/Moscow",
            {
                "title": "Музей",
                "date": "2026-12-10",
                "startTime": "10:00",
                "endTime": "09:00",
                "timeZone": "Europe/London",
            },
        )
        self.assertEqual(response.status_code, 422)
        self.assertEqual(
            response.json()["error"]["fields"]["endTime"],
            "Окончание должно быть позже начала в пределах одной даты",
        )

    def test_period_warnings_include_place_outside_new_period(self):
        response = self.client.get(
            f"/api/v1/trips/{self.trip.pk}/period-warnings?startDate=2026-12-11&endDate=2026-12-13"
        )
        self.assertEqual(response.status_code, 401)
        client, _ = self._client(self.owner)
        response = client.get(
            f"/api/v1/trips/{self.trip.pk}/period-warnings?startDate=2026-12-11&endDate=2026-12-13"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {"warnings": [{"code": "outside_period", "placeId": str(self.place.pk)}]},
        )

    def test_russian_alphabetical_sort_handles_yo(self):
        Trip.objects.create(
            owner=self.owner,
            title="Ялта",
            start_date=date(2027, 1, 1),
            end_date=date(2027, 1, 2),
        )
        Trip.objects.create(
            owner=self.owner,
            title="Ёлка",
            start_date=date(2027, 1, 1),
            end_date=date(2027, 1, 2),
        )
        client, csrf = self._client(self.owner)
        response = client.get("/api/v1/trips?viewerTz=Europe/Moscow")
        titles = [item["title"] for item in response.json()["trips"]]
        self.assertLess(titles.index("Ёлка"), titles.index("Ялта"))

        for title in ("Ялта", "Ёлка"):
            response = self._write(
                client,
                csrf,
                "post",
                f"/api/v1/trips/{self.trip.pk}/places",
                {
                    "title": title,
                    "date": "2026-12-11",
                    "startTime": "10:00",
                    "timeZone": "Europe/London",
                },
            )
            self.assertEqual(response.status_code, 201)
        detail = client.get(f"/api/v1/trips/{self.trip.pk}?viewerTz=Europe/Moscow")
        titles = [place["title"] for place in detail.json()["places"]]
        self.assertLess(titles.index("Ёлка"), titles.index("Ялта"))


class ViewerSnapshotTests(TransactionTestCase):
    def test_trip_detail_reads_one_consistent_snapshot(self):
        owner = User.objects.create_user(
            email="snapshot@example.com",
            password="password123",
        )
        trip = Trip.objects.create(
            owner=owner,
            title="Лондон",
            start_date=date(2026, 12, 10),
            end_date=date(2026, 12, 13),
            budget_kop=10_000,
        )
        Expense.objects.create(
            trip=trip,
            title="Старый расход",
            amount_kop=100,
            category="other",
        )
        read_started = threading.Event()
        continue_read = threading.Event()
        result = {}
        errors = []

        def paused_snapshot(trip_id, budget_kop):
            read_started.set()
            if not continue_read.wait(timeout=10):
                raise TimeoutError("timed out waiting for concurrent write")
            return finance_snapshot(trip_id, budget_kop)

        def read_detail():
            close_old_connections()
            try:
                with patch("viewer.services.finance_snapshot", side_effect=paused_snapshot):
                    result.update(trip_detail(owner.pk, trip.pk, ZoneInfo("Europe/Moscow")))
            except Exception as exc:
                errors.append(exc)
            finally:
                close_old_connections()

        reader = threading.Thread(target=read_detail)
        reader.start()
        self.assertTrue(read_started.wait(timeout=10))
        Trip.objects.filter(pk=trip.pk).update(budget_kop=20_000)
        Expense.objects.create(
            trip=trip,
            title="Новый расход",
            amount_kop=200,
            category="other",
        )
        continue_read.set()
        reader.join(timeout=15)

        self.assertFalse(reader.is_alive())
        self.assertEqual(errors, [])
        self.assertIn(
            (result["budgetKop"], result["spentKop"]),
            {("10000", "100"), ("20000", "300")},
        )
