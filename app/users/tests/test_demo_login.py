from datetime import date
from uuid import UUID

from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings

from trips.models import Trip

User = get_user_model()
DEMO_LOGIN = "/api/v1/auth/demo"


class DemoLoginIsolationTests(TestCase):
    def setUp(self):
        self.real_user = User.objects.create_user(
            email="real-user@example.com",
            password="RealUserPass1!",
        )
        self.real_trip = Trip.objects.create(
            owner=self.real_user,
            title="Личная поездка",
            start_date=date(2026, 12, 1),
            end_date=date(2026, 12, 5),
        )
        self.client = Client(enforce_csrf_checks=True)
        self.client.get("/login/")

    def _post_demo(self):
        return self.client.post(
            DEMO_LOGIN,
            {},
            content_type="application/json",
            headers={"X-CSRFToken": self.client.cookies["csrftoken"].value},
        )

    def test_demo_login_is_disabled_by_default(self):
        login_page = self.client.get("/login/")
        self.assertEqual(login_page.status_code, 200)
        self.assertNotContains(login_page, "data-demo-login")

        welcome_page = self.client.get("/welcome/")
        self.assertEqual(welcome_page.status_code, 200)
        self.assertNotContains(welcome_page, "data-demo-login")

        response = self._post_demo()
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["error"]["code"], "demo_disabled")
        self.assertNotIn("sessionid", self.client.cookies)

    @override_settings(DEMO_LOGIN_ENABLED=True, DEMO_USER_EMAIL="demo@letsgo.local")
    def test_demo_login_uses_dedicated_account_and_isolates_real_users(self):
        welcome_page = self.client.get("/welcome/")
        self.assertEqual(welcome_page.status_code, 200)
        self.assertContains(welcome_page, "data-demo-login")

        response = self._post_demo()
        self.assertEqual(response.status_code, 200)
        demo_id = UUID(response.json()["id"])
        self.assertNotEqual(demo_id, self.real_user.pk)

        demo_user = User.objects.get(pk=demo_id)
        self.assertEqual(demo_user.email, "demo@letsgo.local")
        self.assertFalse(demo_user.has_usable_password())

        trips_resp = self.client.get("/api/v1/trips?viewerTz=Europe/Moscow")
        self.assertEqual(trips_resp.status_code, 200)
        titles = [t["title"] for t in trips_resp.json()["trips"]]
        self.assertIn("Лондон", titles)
        self.assertNotIn("Личная поездка", titles)

        foreign_resp = self.client.get(
            f"/api/v1/trips/{self.real_trip.pk}?viewerTz=Europe/Moscow"
        )
        self.assertEqual(foreign_resp.status_code, 404)
