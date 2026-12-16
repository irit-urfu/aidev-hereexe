from datetime import date
import json
import uuid

from django.contrib.auth import get_user_model
from django.test import Client, TestCase

from trips.models import Trip

User = get_user_model()


class BudgetApiTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            email="fin@example.com",
            password="password123",
        )
        self.other = User.objects.create_user(
            email="other_fin@example.com",
            password="password123",
        )
        self.trip = Trip.objects.create(
            owner=self.owner,
            title="Лондон",
            start_date=date(2026, 12, 10),
            end_date=date(2026, 12, 13),
            budget_kop=10000000,
        )
        self.client_owner = Client(enforce_csrf_checks=True)
        self.client_owner.force_login(self.owner)
        self.page = self.client_owner.get(f"/trips/{self.trip.pk}/budget/")
        csrf = self.client_owner.cookies.get("csrftoken")
        self.csrf = csrf.value if csrf else ""

    def test_put_budget_updates_zero_and_null_and_rejects_invalid(self):
        self.assertEqual(self.page.status_code, 200)

        r_set = self.client_owner.put(
            f"/api/v1/trips/{self.trip.pk}/budget",
            data=json.dumps({"budgetKop": "6000000"}),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=self.csrf,
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        )
        self.assertEqual(r_set.status_code, 200)
        self.trip.refresh_from_db()
        self.assertEqual(self.trip.budget_kop, 6000000)

        r_zero = self.client_owner.put(
            f"/api/v1/trips/{self.trip.pk}/budget",
            data=json.dumps({"budgetKop": "0"}),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=self.csrf,
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        )
        self.assertEqual(r_zero.status_code, 200)
        self.trip.refresh_from_db()
        self.assertEqual(self.trip.budget_kop, 0)

        r_null = self.client_owner.put(
            f"/api/v1/trips/{self.trip.pk}/budget",
            data=json.dumps({"budgetKop": None}),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=self.csrf,
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        )
        self.assertEqual(r_null.status_code, 200)
        self.trip.refresh_from_db()
        self.assertIsNone(self.trip.budget_kop)

        r_bad = self.client_owner.put(
            f"/api/v1/trips/{self.trip.pk}/budget",
            data=json.dumps({"budgetKop": "-5"}),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=self.csrf,
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        )
        self.assertEqual(r_bad.status_code, 422)
        self.assertIn("budgetKop", r_bad.json()["error"]["fields"])

    def test_put_budget_k9_isolation(self):
        other_client = Client(enforce_csrf_checks=True)
        other_client.force_login(self.other)
        other_client.get("/trips/new/")
        other_csrf = other_client.cookies["csrftoken"].value

        r_other = other_client.put(
            f"/api/v1/trips/{self.trip.pk}/budget",
            data=json.dumps({"budgetKop": "100"}),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=other_csrf,
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        )
        self.assertEqual(r_other.status_code, 404)
        self.assertEqual(r_other.json()["error"]["code"], "trip_not_found")
