from datetime import date, datetime, time, timezone
import uuid

from django.contrib.auth import get_user_model
from django.test import Client, TestCase

from finance.models import Expense
from itinerary.models import Place
from trips.models import Trip

User = get_user_model()


class TripDeleteCascadeTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            email="del@example.com",
            password="password123",
        )
        self.other = User.objects.create_user(
            email="other_del@example.com",
            password="password123",
        )
        self.trip1 = Trip.objects.create(
            owner=self.owner,
            title="Лондон",
            start_date=date(2026, 12, 10),
            end_date=date(2026, 12, 13),
            budget_kop=10000000,
        )
        self.trip2 = Trip.objects.create(
            owner=self.owner,
            title="Казань",
            start_date=date(2026, 11, 1),
            end_date=date(2026, 11, 3),
        )
        Place.objects.create(
            trip=self.trip1,
            title="Британский музей",
            local_date=date(2026, 12, 10),
            local_start_time=time(10, 0),
            timezone="Europe/London",
            start_offset_minutes=0,
            start_at_utc=datetime(2026, 12, 10, 10, 0, tzinfo=timezone.utc),
        )
        Expense.objects.create(
            trip=self.trip1,
            title="Отель",
            amount_kop=4500000,
            category="lodging",
        )
        Place.objects.create(
            trip=self.trip2,
            title="Кремль",
            local_date=date(2026, 11, 1),
            local_start_time=time(10, 0),
            timezone="Europe/Moscow",
            start_offset_minutes=180,
            start_at_utc=datetime(2026, 11, 1, 7, 0, tzinfo=timezone.utc),
        )
        Expense.objects.create(
            trip=self.trip2,
            title="Билеты",
            amount_kop=500000,
            category="transport",
        )

    def test_delete_trip_cascades_only_selected_trip_and_supports_idempotency(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.owner)
        client.get(f"/trips/{self.trip1.pk}/")
        csrf = client.cookies["csrftoken"].value
        key = str(uuid.uuid4())

        r1 = client.delete(
            f"/api/v1/trips/{self.trip1.pk}",
            HTTP_X_CSRFTOKEN=csrf,
            HTTP_IDEMPOTENCY_KEY=key,
        )
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r1.json()["id"], str(self.trip1.pk))
        self.assertFalse(Trip.objects.filter(pk=self.trip1.pk).exists())
        self.assertEqual(Place.objects.filter(trip=self.trip1).count(), 0)
        self.assertEqual(Expense.objects.filter(trip=self.trip1).count(), 0)

        # Second trip and its children remain untouched
        self.assertTrue(Trip.objects.filter(pk=self.trip2.pk).exists())
        self.assertEqual(Place.objects.filter(trip=self.trip2).count(), 1)
        self.assertEqual(Expense.objects.filter(trip=self.trip2).count(), 1)

        # Idempotent replay
        r2 = client.delete(
            f"/api/v1/trips/{self.trip1.pk}",
            HTTP_X_CSRFTOKEN=csrf,
            HTTP_IDEMPOTENCY_KEY=key,
        )
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.json()["id"], str(self.trip1.pk))

    def test_delete_other_users_or_missing_trip_returns_404(self):
        other_client = Client(enforce_csrf_checks=True)
        other_client.force_login(self.other)
        other_client.get("/trips/new/")
        csrf = other_client.cookies["csrftoken"].value

        r_other = other_client.delete(
            f"/api/v1/trips/{self.trip1.pk}",
            HTTP_X_CSRFTOKEN=csrf,
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        )
        r_missing = other_client.delete(
            f"/api/v1/trips/{uuid.uuid4()}",
            HTTP_X_CSRFTOKEN=csrf,
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        )
        self.assertEqual(r_other.status_code, 404)
        self.assertEqual(r_missing.status_code, 404)
        self.assertEqual(r_other.json(), r_missing.json())
        self.assertTrue(Trip.objects.filter(pk=self.trip1.pk).exists())
