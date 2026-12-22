from datetime import date
import json
from pathlib import Path
import re
import uuid

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import Client, TestCase

from itinerary.models import Place
from trips.models import Trip

User = get_user_model()


class ResetOrderAcceptanceTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            email="reset_owner@example.com",
            password="password123",
        )
        self.other = User.objects.create_user(
            email="reset_other@example.com",
            password="password123",
        )
        self.trip = Trip.objects.create(
            owner=self.owner,
            title="Лондон",
            start_date=date(2026, 12, 10),
            end_date=date(2026, 12, 13),
        )
        self.client_owner = Client(enforce_csrf_checks=True)
        self.client_owner.force_login(self.owner)
        self.client_owner.get(f"/trips/{self.trip.pk}/")
        self.csrf = self.client_owner.cookies["csrftoken"].value

    def _create_place(self, title, dt, start_t, end_t=None, trip=None):
        target_trip = trip or self.trip
        resp = self.client_owner.post(
            f"/api/v1/trips/{target_trip.pk}/places",
            data=json.dumps(
                {
                    "title": title,
                    "date": dt,
                    "startTime": start_t,
                    "endTime": end_t,
                    "timeZone": "Europe/London",
                }
            ),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=self.csrf,
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        )
        self.assertEqual(resp.status_code, 201)
        return resp.json()["id"]

    def _move_place(self, place_id, direction, trip=None):
        target_trip = trip or self.trip
        resp = self.client_owner.post(
            f"/api/v1/trips/{target_trip.pk}/places/{place_id}/move",
            data=json.dumps({"direction": direction}),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=self.csrf,
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        )
        self.assertEqual(resp.status_code, 200)
        return resp

    def _get_detail(self, trip=None):
        target_trip = trip or self.trip
        resp = self.client_owner.get(
            f"/api/v1/trips/{target_trip.pk}?viewerTz=Europe/Moscow"
        )
        self.assertEqual(resp.status_code, 200)
        return resp.json()

    def _reset_order(self, trip_id=None, data=None, idempotency_key=None, csrf=None):
        target_id = self.trip.pk if trip_id is None else trip_id
        payload = json.dumps({}) if data is None else data
        headers = {}
        if csrf is not False:
            headers["HTTP_X_CSRFTOKEN"] = self.csrf if csrf is None else csrf
        if idempotency_key is not False:
            headers["HTTP_IDEMPOTENCY_KEY"] = (
                str(uuid.uuid4()) if idempotency_key is None else idempotency_key
            )
        return self.client_owner.post(
            f"/api/v1/trips/{target_id}/places/reset-order",
            data=payload,
            content_type="application/json",
            **headers,
        )

    def test_p01_reset_order_restores_chronological_order_and_clears_positions(self):
        p_b = self._create_place("Британский музей", "2026-12-10", "10:00", "12:00")
        p_a = self._create_place("Арка Веллингтона", "2026-12-10", "10:00", "11:00")
        p_later = self._create_place("Тауэрский мост", "2026-12-11", "11:00", "12:30")

        # Enable manual order by moving the later place up
        self._move_place(p_later, "up")

        before = self._get_detail()
        self.assertIs(before.get("manualOrder"), True)
        self.assertEqual([p["id"] for p in before["places"]], [p_a, p_later, p_b])

        resp = self._reset_order()
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json(), {"id": str(self.trip.pk)})

        after = self._get_detail()
        self.assertIs(after.get("manualOrder"), False)
        self.assertEqual([p["id"] for p in after["places"]], [p_a, p_b, p_later])

        self.trip.refresh_from_db()
        self.assertFalse(self.trip.manual_order)
        positions = list(
            Place.objects.filter(trip=self.trip).values_list("position", flat=True)
        )
        self.assertEqual(len(positions), 3)
        self.assertTrue(all(pos is None for pos in positions))

    def test_p02_new_place_after_reset_inserts_chronologically_with_null_position(self):
        p1 = self._create_place("Британский музей", "2026-12-10", "10:00", "12:00")
        p2 = self._create_place("Тауэрский мост", "2026-12-11", "11:00", "12:30")
        p3 = self._create_place("Гайд-парк", "2026-12-12", "15:00", "16:30")

        self._move_place(p3, "up")

        resp = self._reset_order()
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.json(), {"id": str(self.trip.pk)})

        p_early = self._create_place("Утренний кофе", "2026-12-10", "08:00")

        detail = self._get_detail()
        self.assertIs(detail.get("manualOrder"), False)
        self.assertEqual(
            [p["id"] for p in detail["places"]],
            [p_early, p1, p2, p3],
        )

        self.trip.refresh_from_db()
        self.assertFalse(self.trip.manual_order)
        self.assertIsNone(Place.objects.get(pk=p_early).position)

    def test_p03_reset_order_when_already_chronological_or_empty(self):
        # Empty trip (0 places)
        empty_trip = Trip.objects.create(
            owner=self.owner,
            title="Пустая поездка",
            start_date=date(2026, 12, 14),
            end_date=date(2026, 12, 15),
        )
        r_empty = self._reset_order(trip_id=empty_trip.pk, data=json.dumps({}))
        self.assertEqual(r_empty.status_code, 200)
        self.assertEqual(r_empty.json(), {"id": str(empty_trip.pk)})
        detail_empty = self._get_detail(trip=empty_trip)
        self.assertIs(detail_empty.get("manualOrder"), False)
        self.assertEqual(detail_empty["places"], [])

        # Already chronological trip with places: "{}" body
        self._create_place("Британский музей", "2026-12-10", "10:00", "12:00")
        self._create_place("Тауэрский мост", "2026-12-11", "11:00", "12:30")

        r_json = self._reset_order(data=json.dumps({}))
        self.assertEqual(r_json.status_code, 200)
        self.assertEqual(r_json.json(), {"id": str(self.trip.pk)})
        self.assertIs(self._get_detail().get("manualOrder"), False)

        # Already chronological trip with places: empty body b""
        r_blank = self._reset_order(data=b"")
        self.assertEqual(r_blank.status_code, 200)
        self.assertEqual(r_blank.json(), {"id": str(self.trip.pk)})
        self.assertIs(self._get_detail().get("manualOrder"), False)

    def test_p04_idempotency_replay_and_key_reuse_conflict(self):
        p1 = self._create_place("Британский музей", "2026-12-10", "10:00", "12:00")
        p2 = self._create_place("Тауэрский мост", "2026-12-11", "11:00", "12:30")
        self._move_place(p2, "up")

        key = str(uuid.uuid4())
        r_first = self._reset_order(data=json.dumps({}), idempotency_key=key)
        self.assertEqual(r_first.status_code, 200)
        self.assertEqual(r_first.json(), {"id": str(self.trip.pk)})

        # Replay with same Idempotency-Key and same body returns same receipt
        r_replay = self._reset_order(data=json.dumps({}), idempotency_key=key)
        self.assertEqual(r_replay.status_code, 200)
        self.assertEqual(r_replay.json(), {"id": str(self.trip.pk)})

        # Reusing same Idempotency-Key on a different path returns 409 key_reused
        other_trip = Trip.objects.create(
            owner=self.owner,
            title="Эдинбург",
            start_date=date(2026, 12, 16),
            end_date=date(2026, 12, 18),
        )
        r_diff_path = self._reset_order(
            trip_id=other_trip.pk,
            data=json.dumps({}),
            idempotency_key=key,
        )
        self.assertEqual(r_diff_path.status_code, 409)
        self.assertEqual(r_diff_path.json()["error"]["code"], "key_reused")

        # Reusing same Idempotency-Key with a different request body/endpoint returns 409 key_reused
        r_diff_body = self.client_owner.post(
            f"/api/v1/trips/{self.trip.pk}/places",
            data=json.dumps(
                {
                    "title": "Конфликт ключа",
                    "date": "2026-12-12",
                    "startTime": "09:00",
                    "timeZone": "Europe/London",
                }
            ),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=self.csrf,
            HTTP_IDEMPOTENCY_KEY=key,
        )
        self.assertEqual(r_diff_body.status_code, 409)
        self.assertEqual(r_diff_body.json()["error"]["code"], "key_reused")

        # Original places remain intact
        self.assertEqual(
            [p["id"] for p in self._get_detail()["places"]],
            [p1, p2],
        )

    def test_p05_security_and_validation(self):
        # Unauthenticated -> 401 auth_required
        anon = Client(enforce_csrf_checks=True)
        anon.get("/login/")
        anon_csrf = anon.cookies["csrftoken"].value
        r_unauth = anon.post(
            f"/api/v1/trips/{self.trip.pk}/places/reset-order",
            data=json.dumps({}),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=anon_csrf,
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        )
        self.assertEqual(r_unauth.status_code, 401)
        self.assertEqual(r_unauth.json()["error"]["code"], "auth_required")

        # Missing CSRF -> 403 csrf_failed
        r_no_csrf = self._reset_order(csrf=False)
        self.assertEqual(r_no_csrf.status_code, 403)
        self.assertEqual(r_no_csrf.json()["error"]["code"], "csrf_failed")

        # Non-owner trip, non-existent UUID, and invalid UUID -> identical 404 trip_not_found
        other_client = Client(enforce_csrf_checks=True)
        other_client.force_login(self.other)
        other_client.get("/trips/new/")
        other_csrf = other_client.cookies["csrftoken"].value
        r_other = other_client.post(
            f"/api/v1/trips/{self.trip.pk}/places/reset-order",
            data=json.dumps({}),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=other_csrf,
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        )
        r_missing = self._reset_order(trip_id=uuid.uuid4())
        r_invalid = self._reset_order(trip_id="not-a-valid-uuid")

        for resp in (r_other, r_missing, r_invalid):
            self.assertEqual(resp.status_code, 404)
            self.assertEqual(resp.json()["error"]["code"], "trip_not_found")
        self.assertEqual(r_other.json(), r_missing.json())
        self.assertEqual(r_missing.json(), r_invalid.json())

        # Missing Idempotency-Key -> 400 bad_request
        r_no_key = self._reset_order(idempotency_key=False)
        self.assertEqual(r_no_key.status_code, 400)
        self.assertEqual(r_no_key.json()["error"]["code"], "bad_request")

        # Malformed JSON -> 400 bad_request
        r_bad_json = self._reset_order(data="{malformed-json")
        self.assertEqual(r_bad_json.status_code, 400)
        self.assertEqual(r_bad_json.json()["error"]["code"], "bad_request")

        # Non-empty JSON object -> 400 bad_request
        r_non_empty = self._reset_order(data=json.dumps({"extra": 1}))
        self.assertEqual(r_non_empty.status_code, 400)
        self.assertEqual(r_non_empty.json()["error"]["code"], "bad_request")

        # GET method -> 405
        r_get = self.client_owner.get(
            f"/api/v1/trips/{self.trip.pk}/places/reset-order"
        )
        self.assertEqual(r_get.status_code, 405)

    def test_p06_trip_detail_template_and_js_expose_reset_order_control(self):
        resp = self.client_owner.get(f"/trips/{self.trip.pk}/")
        self.assertEqual(resp.status_code, 200)
        html = resp.content.decode("utf-8")

        match = re.search(
            r"<button\b[^>]*\bid=[\"']reset-order-btn[\"'][^>]*>.*?</button>",
            html,
            re.DOTALL,
        )
        self.assertIsNotNone(
            match,
            "Expected #reset-order-btn button in GET /trips/{tripId}/ HTML",
        )
        btn_html = match.group(0)
        self.assertIn("По времени", btn_html)
        self.assertRegex(btn_html, r"\bhidden\b")

        base_dir = Path(settings.BASE_DIR)
        js_path = base_dir / "viewer" / "static" / "viewer" / "trip_detail.js"
        if not js_path.exists():
            js_path = base_dir / "app" / "viewer" / "static" / "viewer" / "trip_detail.js"
        self.assertTrue(js_path.exists(), f"Missing JS file at {js_path}")
        js_source = js_path.read_text(encoding="utf-8")
        self.assertIn("reset-order-btn", js_source)
        self.assertIn("manualOrder", js_source)
        self.assertIn("/places/reset-order", js_source)
