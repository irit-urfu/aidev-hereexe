from datetime import date, datetime, time, timezone
import json
import uuid

from django.contrib.auth import get_user_model
from django.test import Client, TestCase

from finance.models import Expense
from itinerary.models import Place
from trips.models import Trip

User = get_user_model()


class ApiSecurityAcceptanceTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            email="security-owner@example.com",
            password="password123",
        )
        self.other = User.objects.create_user(
            email="security-other@example.com",
            password="password123",
        )
        self.trip = Trip.objects.create(
            owner=self.owner,
            title="Лондон",
            start_date=date(2026, 12, 10),
            end_date=date(2026, 12, 13),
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

    def _client(self, user=None, invalid_session=False):
        client = Client(enforce_csrf_checks=True)
        if user is not None:
            client.force_login(user)
            client.get("/trips/new/")
        else:
            client.get("/login/")
        if invalid_session:
            client.cookies["sessionid"] = "invalid-session-key"
        return client, client.cookies["csrftoken"].value

    def _operations(self):
        trip = self.trip.pk
        place = self.place.pk
        expense = self.expense.pk
        return [
            ("get", "/api/v1/trips?viewerTz=Europe/Moscow", None),
            ("get", f"/api/v1/trips/{trip}?viewerTz=Europe/Moscow", None),
            ("get", f"/api/v1/trips/{trip}/period-warnings?startDate=2026-12-10&endDate=2026-12-13", None),
            ("patch", f"/api/v1/trips/{trip}", {}),
            ("delete", f"/api/v1/trips/{trip}", None),
            ("post", f"/api/v1/trips/{trip}/places/preview?viewerTz=Europe/Moscow", {}),
            ("post", f"/api/v1/trips/{trip}/places", {}),
            ("patch", f"/api/v1/trips/{trip}/places/{place}", {}),
            ("delete", f"/api/v1/trips/{trip}/places/{place}", None),
            ("post", f"/api/v1/trips/{trip}/places/{place}/move", {"direction": "up"}),
            ("put", f"/api/v1/trips/{trip}/budget", {"budgetKop": "100"}),
            ("post", f"/api/v1/trips/{trip}/expenses", {}),
            ("patch", f"/api/v1/trips/{trip}/expenses/{expense}", {}),
            ("delete", f"/api/v1/trips/{trip}/expenses/{expense}", None),
        ]

    def _send(self, client, csrf, method, path, payload, include_csrf=True):
        headers = {"HTTP_IDEMPOTENCY_KEY": str(uuid.uuid4())}
        if include_csrf:
            headers["HTTP_X_CSRFTOKEN"] = csrf
        return getattr(client, method)(
            path,
            data="" if payload is None else json.dumps(payload),
            content_type="application/json",
            **headers,
        )

    def test_every_trip_endpoint_rejects_missing_invalid_and_foreign_actors(self):
        guests = [self._client(), self._client(invalid_session=True)]
        for client, csrf in guests:
            for method, path, payload in self._operations():
                with self.subTest(access="missing/invalid", method=method, path=path):
                    response = self._send(client, csrf, method, path, payload)
                    self.assertEqual(response.status_code, 401)
                    self.assertEqual(response.json()["error"]["code"], "auth_required")

        client, csrf = self._client(self.other)
        for method, path, payload in self._operations()[1:]:
            with self.subTest(access="foreign", method=method, path=path):
                response = self._send(client, csrf, method, path, payload)
                self.assertEqual(response.status_code, 404)
                self.assertEqual(response.json()["error"]["code"], "trip_not_found")

        response = self._send(client, csrf, *self._operations()[0])
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"trips": []})

    def test_every_mutation_requires_csrf(self):
        client, csrf = self._client(self.owner)
        for method, path, payload in self._operations():
            if method == "get":
                continue
            with self.subTest(method=method, path=path):
                response = self._send(client, csrf, method, path, payload, include_csrf=False)
                self.assertEqual(response.status_code, 403)
                self.assertEqual(response.json()["error"]["code"], "csrf_failed")

    def test_trip_delete_replay_returns_original_receipt(self):
        client, csrf = self._client(self.owner)
        key = uuid.uuid4()
        first = client.delete(
            f"/api/v1/trips/{self.trip.pk}",
            HTTP_X_CSRFTOKEN=csrf,
            HTTP_IDEMPOTENCY_KEY=str(key),
        )
        second = client.delete(
            f"/api/v1/trips/{self.trip.pk}",
            HTTP_X_CSRFTOKEN=csrf,
            HTTP_IDEMPOTENCY_KEY=str(key),
        )
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertEqual(second.json(), first.json())

    def test_xss_and_sql_strings_remain_data(self):
        client, csrf = self._client(self.owner)
        xss = "<img src=x onerror=alert(1)>"
        response = self._send(
            client,
            csrf,
            "post",
            "/api/v1/trips",
            {
                "title": xss,
                "startDate": "2026-12-10",
                "endDate": "2026-12-13",
                "description": "<script>alert('x')</script>",
            },
        )
        self.assertEqual(response.status_code, 201)
        trip_id = response.json()["id"]
        for path, payload in [
            (
                f"/api/v1/trips/{trip_id}/places",
                {
                    "title": "'; DROP TABLE trips_trip; --",
                    "date": "2026-12-10",
                    "startTime": "10:00",
                    "timeZone": "Europe/London",
                },
            ),
            (
                f"/api/v1/trips/{trip_id}/expenses",
                {"title": xss, "amountKop": "100", "category": "other"},
            ),
        ]:
            response = self._send(client, csrf, "post", path, payload)
            self.assertEqual(response.status_code, 201)

        page = client.get(f"/trips/{trip_id}/")
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "&lt;img src=x onerror=alert(1)&gt;")
        self.assertNotContains(page, xss)
        self.assertTrue(Trip.objects.filter(pk=trip_id).exists())
        self.assertEqual(Expense.objects.filter(trip_id=trip_id).count(), 1)

        response = client.get(
            "/api/v1/trips?viewerTz=Europe%2FMoscow%27%20OR%201%3D1%20--"
        )
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["error"]["code"], "invalid_timezone")
