from datetime import date
import json
import uuid

from django.contrib.auth import get_user_model
from django.test import Client, TestCase

from trips.models import Trip

User = get_user_model()


class TripUpdateTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            email="upd@example.com",
            password="password123",
        )
        self.other = User.objects.create_user(
            email="other_upd@example.com",
            password="password123",
        )
        self.trip = Trip.objects.create(
            owner=self.owner,
            title="Лондон",
            start_date=date(2026, 12, 10),
            end_date=date(2026, 12, 13),
            description="Старое описание",
            budget_kop=10000000,
        )

    def _client(self, user):
        client = Client(enforce_csrf_checks=True)
        client.force_login(user)
        page = client.get(f"/trips/{self.trip.pk}/edit/")
        csrf_token = client.cookies.get("csrftoken")
        return client, (csrf_token.value if csrf_token else ""), page

    def test_patch_trip_updates_fields_and_preserves_or_clears_budget(self):
        client, csrf_token, page = self._client(self.owner)
        self.assertEqual(page.status_code, 200)

        # Omitted budgetKop preserves existing 10000000
        r1 = client.patch(
            f"/api/v1/trips/{self.trip.pk}",
            data=json.dumps(
                {
                    "title": "Лондон зимой",
                    "startDate": "2020-01-01",
                    "endDate": "2020-01-05",
                    "description": "Новое описание",
                }
            ),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf_token,
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        )
        self.assertEqual(r1.status_code, 200)
        self.trip.refresh_from_db()
        self.assertEqual(self.trip.title, "Лондон зимой")
        self.assertEqual(self.trip.start_date, date(2020, 1, 1))
        self.assertEqual(self.trip.budget_kop, 10000000)

        # Explicit null clears budget
        r2 = client.patch(
            f"/api/v1/trips/{self.trip.pk}",
            data=json.dumps(
                {
                    "title": "Лондон зимой",
                    "startDate": "2020-01-01",
                    "endDate": "2020-01-05",
                    "description": "",
                    "budgetKop": None,
                }
            ),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf_token,
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        )
        self.assertEqual(r2.status_code, 200)
        self.trip.refresh_from_db()
        self.assertIsNone(self.trip.budget_kop)

    def test_patch_trip_rejects_reverse_dates_and_non_owner(self):
        client, csrf_token, _ = self._client(self.owner)
        r_bad = client.patch(
            f"/api/v1/trips/{self.trip.pk}",
            data=json.dumps(
                {
                    "title": "Лондон",
                    "startDate": "2026-12-13",
                    "endDate": "2026-12-10",
                    "description": "",
                }
            ),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf_token,
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        )
        self.assertEqual(r_bad.status_code, 422)
        self.assertIn("endDate", r_bad.json()["error"]["fields"])

        other_client = Client(enforce_csrf_checks=True)
        other_client.force_login(self.other)
        other_client.get("/trips/new/")
        other_csrf = other_client.cookies["csrftoken"].value
        r_other = other_client.patch(
            f"/api/v1/trips/{self.trip.pk}",
            data=json.dumps(
                {
                    "title": "Взлом",
                    "startDate": "2026-12-10",
                    "endDate": "2026-12-13",
                    "description": "",
                }
            ),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=other_csrf,
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        )
        self.assertEqual(r_other.status_code, 404)
        self.assertEqual(r_other.json()["error"]["code"], "trip_not_found")

    def test_period_warnings_endpoint_returns_list_without_modifying_trip(self):
        client = Client()
        client.force_login(self.owner)
        resp = client.get(
            f"/api/v1/trips/{self.trip.pk}/period-warnings?startDate=2026-12-10&endDate=2026-12-11"
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json(), {"warnings": []})
        self.trip.refresh_from_db()
        self.assertEqual(self.trip.end_date, date(2026, 12, 13))
