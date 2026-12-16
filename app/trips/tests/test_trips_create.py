import json
import uuid

from django.contrib.auth import get_user_model
from django.test import Client, TestCase

from trips.models import Trip
from users.access import TripNotFound, require_owned_trip

User = get_user_model()


class TripCreateAndAccessTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            email="owner@example.com",
            password="password123",
        )
        self.other = User.objects.create_user(
            email="other@example.com",
            password="password123",
        )

    def _auth_client(self, user):
        client = Client(enforce_csrf_checks=True)
        client.force_login(user)
        page = client.get("/trips/new/")
        csrf_token = client.cookies["csrftoken"].value
        return client, csrf_token, page

    def _post_trip(self, client, csrf_token, payload, key=None):
        return client.post(
            "/api/v1/trips",
            data=json.dumps(payload),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf_token,
            HTTP_IDEMPOTENCY_KEY=str(key or uuid.uuid4()),
        )

    def test_create_trip_with_budget_and_past_long_or_single_day_dates(self):
        client, csrf_token, page = self._auth_client(self.owner)
        self.assertEqual(page.status_code, 200)

        r1 = self._post_trip(
            client,
            csrf_token,
            {
                "title": "Лондон",
                "startDate": "2026-12-10",
                "endDate": "2026-12-13",
                "description": "Музеи и прогулки по городу",
                "budgetKop": "10000000",
            },
        )
        self.assertEqual(r1.status_code, 201)
        trip_id = uuid.UUID(r1.json()["id"])
        trip = Trip.objects.get(pk=trip_id)
        self.assertEqual(trip.owner_id, self.owner.pk)
        self.assertEqual(trip.budget_kop, 10000000)

        # Single day in the past without budget
        r2 = self._post_trip(
            client,
            csrf_token,
            {
                "title": "Прогулка",
                "startDate": "2020-01-15",
                "endDate": "2020-01-15",
            },
        )
        self.assertEqual(r2.status_code, 201)
        t2 = Trip.objects.get(pk=r2.json()["id"])
        self.assertIsNone(t2.budget_kop)

        # Zero budget is distinct from null, duration > 365 days allowed
        r3 = self._post_trip(
            client,
            csrf_token,
            {
                "title": "Кругосветка",
                "startDate": "2025-01-01",
                "endDate": "2026-06-01",
                "budgetKop": "0",
            },
        )
        self.assertEqual(r3.status_code, 201)
        t3 = Trip.objects.get(pk=r3.json()["id"])
        self.assertEqual(t3.budget_kop, 0)

    def test_create_trip_validation_errors(self):
        client, csrf_token, _ = self._auth_client(self.owner)

        bad_cases = [
            (
                {
                    "title": "",
                    "startDate": "2026-12-10",
                    "endDate": "2026-12-13",
                },
                "title",
            ),
            (
                {
                    "title": "А" * 101,
                    "startDate": "2026-12-10",
                    "endDate": "2026-12-13",
                },
                "title",
            ),
            (
                {
                    "title": "Лондон",
                    "startDate": "2026-12-13",
                    "endDate": "2026-12-10",
                },
                "endDate",
            ),
            (
                {
                    "title": "Лондон",
                    "startDate": "2026-12-10",
                    "endDate": "2026-12-13",
                    "description": "x" * 5001,
                },
                "description",
            ),
            (
                {
                    "title": "Лондон",
                    "startDate": "2026-12-10",
                    "endDate": "2026-12-13",
                    "budgetKop": "-1",
                },
                "budgetKop",
            ),
            (
                {
                    "title": "Лондон",
                    "startDate": "2026-12-10",
                    "endDate": "2026-12-13",
                    "budgetKop": "12.5",
                },
                "budgetKop",
            ),
        ]
        for payload, field in bad_cases:
            with self.subTest(field=field, payload=payload):
                resp = self._post_trip(client, csrf_token, payload)
                self.assertEqual(resp.status_code, 422)
                body = resp.json()
                self.assertEqual(body["error"]["code"], "validation")
                self.assertIn(field, body["error"]["fields"])

    def test_create_trip_idempotency_and_security(self):
        guest = Client(enforce_csrf_checks=True)
        resp_guest = guest.post(
            "/api/v1/trips",
            data="{}",
            content_type="application/json",
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        )
        self.assertEqual(resp_guest.status_code, 403)

        guest_page = guest.get("/trips/new/")
        self.assertEqual(guest_page.status_code, 302)
        self.assertIn("/login/", guest_page["Location"])

        client, csrf_token, _ = self._auth_client(self.owner)
        key = uuid.uuid4()
        payload = {
            "title": "Лондон",
            "startDate": "2026-12-10",
            "endDate": "2026-12-13",
        }
        r1 = self._post_trip(client, csrf_token, payload, key=key)
        r2 = self._post_trip(client, csrf_token, payload, key=key)
        self.assertEqual(r1.status_code, 201)
        self.assertEqual(r2.status_code, 201)
        self.assertEqual(r1.json()["id"], r2.json()["id"])
        self.assertEqual(Trip.objects.filter(owner=self.owner).count(), 1)

        r3 = self._post_trip(
            client,
            csrf_token,
            {"title": "Париж", "startDate": "2026-12-10", "endDate": "2026-12-13"},
            key=key,
        )
        self.assertEqual(r3.status_code, 409)
        self.assertEqual(r3.json()["error"]["code"], "key_reused")

    def test_require_owned_trip_k9_isolation(self):
        trip = Trip.objects.create(
            owner=self.owner,
            title="Лондон",
            start_date="2026-12-10",
            end_date="2026-12-13",
        )
        ref = require_owned_trip(self.owner.pk, trip.pk)
        self.assertEqual(ref.id, trip.pk)
        self.assertEqual(ref.owner_id, self.owner.pk)

        with self.assertRaises(TripNotFound):
            require_owned_trip(self.other.pk, trip.pk)

        with self.assertRaises(TripNotFound):
            require_owned_trip(self.other.pk, uuid.uuid4())
