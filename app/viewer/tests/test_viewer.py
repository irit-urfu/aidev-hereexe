from datetime import date, timedelta
import uuid
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.test import Client, TestCase

from trips.models import Trip

User = get_user_model()


class ViewerTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            email="viewer@example.com",
            password="password123",
        )
        self.other = User.objects.create_user(
            email="other_viewer@example.com",
            password="password123",
        )
        self.client_owner = Client()
        self.client_owner.force_login(self.owner)

    def test_trips_list_groups_and_sorts_by_viewer_timezone(self):
        today = date.today()
        t_past_old = Trip.objects.create(
            owner=self.owner,
            title="Старая",
            start_date=today - timedelta(days=30),
            end_date=today - timedelta(days=25),
        )
        t_past_recent = Trip.objects.create(
            owner=self.owner,
            title="Недавняя",
            start_date=today - timedelta(days=10),
            end_date=today - timedelta(days=5),
        )
        t_current = Trip.objects.create(
            owner=self.owner,
            title="Текущая",
            start_date=today - timedelta(days=1),
            end_date=today + timedelta(days=2),
            budget_kop=50000,
        )
        t_upcoming_b = Trip.objects.create(
            owner=self.owner,
            title="Бета",
            start_date=today + timedelta(days=5),
            end_date=today + timedelta(days=8),
        )
        t_upcoming_a = Trip.objects.create(
            owner=self.owner,
            title="Альфа",
            start_date=today + timedelta(days=5),
            end_date=today + timedelta(days=9),
        )
        # Other user's trip must not appear
        Trip.objects.create(
            owner=self.other,
            title="Чужая",
            start_date=today,
            end_date=today + timedelta(days=1),
        )

        resp = self.client_owner.get("/api/v1/trips?viewerTz=Europe/Moscow")
        self.assertEqual(resp.status_code, 200)
        trips = resp.json()["trips"]
        self.assertEqual(
            [item["id"] for item in trips],
            [
                str(t_current.pk),
                str(t_upcoming_a.pk),
                str(t_upcoming_b.pk),
                str(t_past_recent.pk),
                str(t_past_old.pk),
            ],
        )
        self.assertEqual(trips[0]["status"], "current")
        self.assertEqual(trips[0]["budgetKop"], "50000")
        self.assertEqual(trips[0]["spentKop"], "0")
        self.assertEqual(trips[1]["status"], "upcoming")
        self.assertIsNone(trips[1]["budgetKop"])
        self.assertEqual(trips[3]["status"], "completed")

    def test_trips_list_requires_valid_viewer_tz(self):
        resp_missing = self.client_owner.get("/api/v1/trips")
        self.assertEqual(resp_missing.status_code, 422)
        self.assertEqual(resp_missing.json()["error"]["code"], "invalid_timezone")

        resp_bad = self.client_owner.get("/api/v1/trips?viewerTz=Mars/Olympus")
        self.assertEqual(resp_bad.status_code, 422)
        self.assertEqual(resp_bad.json()["error"]["code"], "invalid_timezone")

    def test_trip_detail_api_and_k9_isolation(self):
        today = date.today()
        trip = Trip.objects.create(
            owner=self.owner,
            title="Лондон",
            start_date=today + timedelta(days=1),
            end_date=today + timedelta(days=4),
            description="Музеи и прогулки",
            budget_kop=10000000,
        )
        other_trip = Trip.objects.create(
            owner=self.other,
            title="Секрет",
            start_date=today,
            end_date=today + timedelta(days=1),
        )

        resp = self.client_owner.get(f"/api/v1/trips/{trip.pk}?viewerTz=Europe/Moscow")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data["title"], "Лондон")
        self.assertEqual(data["budgetKop"], "10000000")
        self.assertEqual(data["spentKop"], "0")
        self.assertEqual(data["remainingKop"], "10000000")
        self.assertEqual(data["overKop"], "0")
        self.assertEqual(data["places"], [])
        self.assertEqual(data["expenses"], [])

        r_other = self.client_owner.get(f"/api/v1/trips/{other_trip.pk}?viewerTz=Europe/Moscow")
        r_missing = self.client_owner.get(f"/api/v1/trips/{uuid.uuid4()}?viewerTz=Europe/Moscow")
        r_bad_uuid = self.client_owner.get("/api/v1/trips/not-a-uuid?viewerTz=Europe/Moscow")
        self.assertEqual(r_other.status_code, 404)
        self.assertEqual(r_missing.status_code, 404)
        self.assertEqual(r_bad_uuid.status_code, 404)
        self.assertEqual(r_other.json(), r_missing.json())
        self.assertEqual(r_other.json()["error"]["code"], "trip_not_found")

    def test_trip_pages_render_and_require_auth(self):
        trip = Trip.objects.create(
            owner=self.owner,
            title="Лондон",
            start_date=date(2026, 12, 10),
            end_date=date(2026, 12, 13),
        )
        page = self.client_owner.get(f"/trips/{trip.pk}/")
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "Лондон")
        self.assertContains(page, "К моим поездкам")
