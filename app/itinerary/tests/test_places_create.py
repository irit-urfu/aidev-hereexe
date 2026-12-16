from datetime import date
import json
import uuid

from django.contrib.auth import get_user_model
from django.test import Client, TestCase

from itinerary.models import Place
from trips.models import Trip

User = get_user_model()


class PlaceCreateAndTimezoneTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            email="itin@example.com",
            password="password123",
        )
        self.other = User.objects.create_user(
            email="other_itin@example.com",
            password="password123",
        )
        self.trip = Trip.objects.create(
            owner=self.owner,
            title="Лондон",
            start_date=date(2026, 12, 10),
            end_date=date(2026, 12, 13),
        )

    def _client(self, user):
        client = Client(enforce_csrf_checks=True)
        client.force_login(user)
        page = client.get(f"/trips/{self.trip.pk}/places/new/")
        csrf = client.cookies.get("csrftoken")
        return client, (csrf.value if csrf else ""), page

    def test_create_place_and_dual_time_and_different_dates(self):
        client, csrf, page = self._client(self.owner)
        self.assertEqual(page.status_code, 200)

        # British Museum: 10.12.2026 10:00-12:00 Europe/London -> 13:00-15:00 Europe/Moscow
        r_prev = client.post(
            f"/api/v1/trips/{self.trip.pk}/places/preview?viewerTz=Europe/Moscow",
            data=json.dumps(
                {
                    "title": "Британский музей",
                    "date": "2026-12-10",
                    "startTime": "10:00",
                    "endTime": "12:00",
                    "timeZone": "Europe/London",
                }
            ),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf,
        )
        self.assertEqual(r_prev.status_code, 200)
        visit = r_prev.json()["visit"]
        self.assertEqual(visit["userStartDate"], "2026-12-10")
        self.assertEqual(visit["userStartTime"], "13:00")
        self.assertEqual(visit["userEndTime"], "15:00")
        self.assertEqual(visit["startOffsetMinutes"], 0)
        self.assertEqual(r_prev.json()["warnings"], [])

        r_create = client.post(
            f"/api/v1/trips/{self.trip.pk}/places",
            data=json.dumps(
                {
                    "title": "Британский музей",
                    "date": "2026-12-10",
                    "startTime": "10:00",
                    "endTime": "12:00",
                    "timeZone": "Europe/London",
                }
            ),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf,
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        )
        self.assertEqual(r_create.status_code, 201)
        self.assertEqual(Place.objects.filter(trip=self.trip).count(), 1)

        # Evening walk: 22:30 London -> 01:30 next day in Moscow
        r_walk = client.post(
            f"/api/v1/trips/{self.trip.pk}/places/preview?viewerTz=Europe/Moscow",
            data=json.dumps(
                {
                    "title": "Вечерняя прогулка",
                    "date": "2026-12-10",
                    "startTime": "22:30",
                    "timeZone": "Europe/London",
                }
            ),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf,
        )
        self.assertEqual(r_walk.status_code, 200)
        self.assertEqual(r_walk.json()["visit"]["userStartDate"], "2026-12-11")
        self.assertEqual(r_walk.json()["visit"]["userStartTime"], "01:30")
        self.assertIsNone(r_walk.json()["visit"]["userEndTime"])

    def test_dst_gap_rejected_and_ambiguous_requires_choice(self):
        client, csrf, _ = self._client(self.owner)

        # Spring forward in Europe/London: 2026-03-29 01:30 does not exist
        r_gap = client.post(
            f"/api/v1/trips/{self.trip.pk}/places/preview?viewerTz=Europe/Moscow",
            data=json.dumps(
                {
                    "title": "Переход вперёд",
                    "date": "2026-03-29",
                    "startTime": "01:30",
                    "timeZone": "Europe/London",
                }
            ),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf,
        )
        self.assertEqual(r_gap.status_code, 422)
        self.assertEqual(r_gap.json()["error"]["code"], "time_gap")

        # Fall back in Europe/London: 2026-10-25 01:30 occurs twice (UTC+60 and UTC+0)
        r_amb = client.post(
            f"/api/v1/trips/{self.trip.pk}/places/preview?viewerTz=Europe/Moscow",
            data=json.dumps(
                {
                    "title": "Повторный час",
                    "date": "2026-10-25",
                    "startTime": "01:30",
                    "timeZone": "Europe/London",
                }
            ),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf,
        )
        self.assertEqual(r_amb.status_code, 422)
        self.assertEqual(r_amb.json()["error"]["code"], "time_ambiguous")
        self.assertIn("startOffsetMinutes", r_amb.json()["error"]["options"])

        # Providing chosen offset succeeds
        r_chosen = client.post(
            f"/api/v1/trips/{self.trip.pk}/places",
            data=json.dumps(
                {
                    "title": "Повторный час",
                    "date": "2026-10-25",
                    "startTime": "01:30",
                    "timeZone": "Europe/London",
                    "startOffsetMinutes": 60,
                }
            ),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf,
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        )
        self.assertEqual(r_chosen.status_code, 201)

    def test_overlap_and_outside_period_warnings_do_not_block_save(self):
        client, csrf, _ = self._client(self.owner)
        client.post(
            f"/api/v1/trips/{self.trip.pk}/places",
            data=json.dumps(
                {
                    "title": "Британский музей",
                    "date": "2026-12-10",
                    "startTime": "10:00",
                    "endTime": "12:00",
                    "timeZone": "Europe/London",
                }
            ),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf,
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        )

        # Boundary 12:00-13:00 does NOT overlap
        r_adj = client.post(
            f"/api/v1/trips/{self.trip.pk}/places/preview?viewerTz=Europe/Moscow",
            data=json.dumps(
                {
                    "title": "Обед",
                    "date": "2026-12-10",
                    "startTime": "12:00",
                    "endTime": "13:00",
                    "timeZone": "Europe/London",
                }
            ),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf,
        )
        self.assertEqual(r_adj.status_code, 200)
        self.assertEqual(r_adj.json()["warnings"], [])

        # Point at 10:00 (left boundary of 10:00-12:00) does NOT overlap (ФТ-30)
        r_point_boundary = client.post(
            f"/api/v1/trips/{self.trip.pk}/places/preview?viewerTz=Europe/Moscow",
            data=json.dumps(
                {
                    "title": "Встреча у входа",
                    "date": "2026-12-10",
                    "startTime": "10:00",
                    "timeZone": "Europe/London",
                }
            ),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf,
        )
        self.assertEqual(r_point_boundary.status_code, 200)
        self.assertEqual(r_point_boundary.json()["warnings"], [])

        # Unknown placeId in preview returns 404 place_not_found
        r_missing_place = client.post(
            f"/api/v1/trips/{self.trip.pk}/places/preview?viewerTz=Europe/Moscow",
            data=json.dumps(
                {
                    "placeId": str(uuid.uuid4()),
                    "title": "Обед",
                    "date": "2026-12-10",
                    "startTime": "12:00",
                    "timeZone": "Europe/London",
                }
            ),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf,
        )
        self.assertEqual(r_missing_place.status_code, 404)
        self.assertEqual(r_missing_place.json()["error"]["code"], "place_not_found")

        # 11:00-13:00 on 2026-12-10 overlaps; 2026-12-20 is outside_period
        r_warn = client.post(
            f"/api/v1/trips/{self.trip.pk}/places/preview?viewerTz=Europe/Moscow",
            data=json.dumps(
                {
                    "title": "Конфликт",
                    "date": "2026-12-10",
                    "startTime": "11:00",
                    "endTime": "13:00",
                    "timeZone": "Europe/London",
                }
            ),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf,
        )
        self.assertEqual(r_warn.status_code, 200)
        codes = [w["code"] for w in r_warn.json()["warnings"]]
        self.assertIn("overlap", codes)

        r_out = client.post(
            f"/api/v1/trips/{self.trip.pk}/places",
            data=json.dumps(
                {
                    "title": "Вне дат",
                    "date": "2026-12-20",
                    "startTime": "11:00",
                    "timeZone": "Europe/London",
                }
            ),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=csrf,
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        )
        self.assertEqual(r_out.status_code, 201)
