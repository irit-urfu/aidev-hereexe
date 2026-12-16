from datetime import date, datetime, time, timezone
import json
from pathlib import Path
import uuid

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import IntegrityError, connection, transaction
from django.test import Client, TestCase, override_settings

from itinerary.models import Place
from trips.models import Trip

User = get_user_model()


class FinalReviewRegressionTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            email="review-owner@example.com",
            password="OwnerPassword123!",
        )
        self.trip = Trip.objects.create(
            owner=self.owner,
            title="Лондон",
            start_date=date(2026, 12, 10),
            end_date=date(2026, 12, 13),
            budget_kop=10_000_000,
        )

    def _authed_client(self, user=None):
        client = Client(enforce_csrf_checks=True)
        client.force_login(user or self.owner)
        client.get("/trips/new/")
        return client, client.cookies["csrftoken"].value

    @override_settings(DEMO_LOGIN_ENABLED=True, DEMO_USER_EMAIL="demo@letsgo.local")
    def test_demo_login_refuses_existing_password_protected_account(self):
        victim = User.objects.create_user(
            email="demo@letsgo.local",
            password="VictimRealPassword1!",
        )
        Trip.objects.create(
            owner=victim,
            title="Приватная поездка жертвы",
            start_date=date(2026, 12, 1),
            end_date=date(2026, 12, 2),
        )
        anon = Client(enforce_csrf_checks=True)
        anon.get("/login/")
        resp = anon.post(
            "/api/v1/auth/demo",
            {},
            content_type="application/json",
            headers={"X-CSRFToken": anon.cookies["csrftoken"].value},
        )
        self.assertEqual(resp.status_code, 409)
        self.assertEqual(resp.json()["error"]["code"], "demo_account_conflict")
        self.assertNotIn("sessionid", anon.cookies)

    @override_settings(DEMO_LOGIN_ENABLED=True, DEMO_USER_EMAIL="demo@letsgo.local")
    def test_register_rejects_reserved_demo_email_when_demo_enabled(self):
        anon = Client(enforce_csrf_checks=True)
        anon.get("/register/")
        resp = anon.post(
            "/api/v1/auth/register",
            {"email": "demo@letsgo.local", "password": "SomeStrongPassword1!"},
            content_type="application/json",
            headers={"X-CSRFToken": anon.cookies["csrftoken"].value},
        )
        self.assertEqual(resp.status_code, 422)
        self.assertEqual(resp.json()["error"]["code"], "email_taken")

    def test_move_place_respects_russian_yo_order(self):
        utc_dt = datetime(2026, 12, 10, 10, 0, tzinfo=timezone.utc)
        for title in ("Ялта", "Абрикос", "Ёлка"):
            Place.objects.create(
                trip=self.trip,
                title=title,
                local_date=date(2026, 12, 10),
                local_start_time=time(10, 0),
                timezone="Europe/London",
                start_offset_minutes=0,
                start_at_utc=utc_dt,
            )

        client, csrf = self._authed_client()
        before = client.get(f"/api/v1/trips/{self.trip.pk}?viewerTz=Europe/Moscow")
        self.assertEqual(before.status_code, 200)
        before_titles = [p["title"] for p in before.json()["places"]]
        self.assertEqual(before_titles, ["Абрикос", "Ёлка", "Ялта"])

        yolka = Place.objects.get(trip=self.trip, title="Ёлка")
        move_resp = client.post(
            f"/api/v1/trips/{self.trip.pk}/places/{yolka.pk}/move",
            data=json.dumps({"direction": "up"}),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf,
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        )
        self.assertEqual(move_resp.status_code, 200)

        after = client.get(f"/api/v1/trips/{self.trip.pk}?viewerTz=Europe/Moscow")
        after_titles = [p["title"] for p in after.json()["places"]]
        self.assertEqual(after_titles, ["Ёлка", "Абрикос", "Ялта"])

    def test_expense_huge_digit_string_returns_422_not_500(self):
        client, csrf = self._authed_client()
        resp = client.post(
            f"/api/v1/trips/{self.trip.pk}/expenses",
            data=json.dumps(
                {
                    "title": "Огромная сумма",
                    "amountKop": "1" + ("0" * 5000),
                    "category": "other",
                }
            ),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf,
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        )
        self.assertEqual(resp.status_code, 422)
        self.assertEqual(resp.json()["error"]["code"], "validation")
        self.assertIn("amountKop", resp.json()["error"]["fields"])

    def test_trip_budget_kop_db_rejects_fractional_numeric(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                with connection.cursor() as cursor:
                    cursor.execute(
                        "UPDATE trips_trip SET budget_kop = 12.5 WHERE id = %s",
                        [str(self.trip.pk)],
                    )

    def test_place_edit_page_includes_utc_timezone_option(self):
        place = Place.objects.create(
            trip=self.trip,
            title="Нулевой меридиан",
            local_date=date(2026, 12, 10),
            local_start_time=time(10, 0),
            timezone="UTC",
            start_offset_minutes=0,
            start_at_utc=datetime(2026, 12, 10, 10, 0, tzinfo=timezone.utc),
        )
        client, _ = self._authed_client()
        resp = client.get(f"/trips/{self.trip.pk}/places/{place.pk}/edit/")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, '<option value="UTC" selected>UTC</option>', html=True)

    def test_trip_detail_has_mobile_menu_toggle_and_primary_nav(self):
        client, _ = self._authed_client()
        resp = client.get(f"/trips/{self.trip.pk}/")
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'id="mobile-menu-toggle"')
        self.assertContains(resp, 'id="primary-nav"')

    def test_templates_use_russian_ui_labels_and_current_css_version(self):
        client, _ = self._authed_client()
        forbidden_english = [
            "DIRECT ROUTE TERMINAL",
            "BOARDING PASS",
            "IDEA → JOURNEY",
            "TRIP PLAN",
            "ROUTE CONFIG",
            "WAYPOINT",
            "DUAL TIMEZONE",
            "BUDGET LIMIT",
            "EXPENSE ENTRY",
            "NOT FOUND",
            "Fly Direct",
            "Travel Terminal",
        ]
        urls = [
            "/welcome/",
            "/login/",
            "/trips/",
            f"/trips/{self.trip.pk}/",
            "/trips/new/",
            f"/trips/{self.trip.pk}/places/new/",
            f"/trips/{self.trip.pk}/budget/",
            f"/trips/{self.trip.pk}/expenses/new/",
        ]
        for url in urls:
            with self.subTest(url=url):
                resp = client.get(url)
                self.assertEqual(resp.status_code, 200)
                body = resp.content.decode("utf-8")
                self.assertNotIn("access.css?v=7", body)
                for phrase in forbidden_english:
                    self.assertNotIn(phrase, body)

    def test_unused_hero_plane_jpg_removed(self):
        stale_asset = Path(settings.BASE_DIR) / "users" / "static" / "users" / "hero-plane.jpg"
        self.assertFalse(stale_asset.exists())
