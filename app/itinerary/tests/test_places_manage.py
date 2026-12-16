from datetime import date, time
import json
import uuid

from django.contrib.auth import get_user_model
from django.test import Client, TestCase

from itinerary.models import Place
from trips.models import Trip

User = get_user_model()


class PlaceManageAndOrderTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            email="manage_itin@example.com",
            password="password123",
        )
        self.other = User.objects.create_user(
            email="other_manage_itin@example.com",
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
        self.client_owner.get(f"/trips/{self.trip.pk}/places/new/")
        self.csrf = self.client_owner.cookies["csrftoken"].value

    def _create_place(self, title, dt, start_t, end_t=None):
        resp = self.client_owner.post(
            f"/api/v1/trips/{self.trip.pk}/places",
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

    def test_manual_order_persists_across_reopen_and_appends_new_places(self):
        p1 = self._create_place("Британский музей", "2026-12-10", "10:00", "12:00")
        p2 = self._create_place("Тауэрский мост", "2026-12-11", "11:00", "12:30")
        p3 = self._create_place("Гайд-парк", "2026-12-12", "15:00", "16:30")

        # Move Гайд-парк up before Тауэрский мост
        r_move = self.client_owner.post(
            f"/api/v1/trips/{self.trip.pk}/places/{p3}/move",
            data=json.dumps({"direction": "up"}),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=self.csrf,
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        )
        self.assertEqual(r_move.status_code, 200)

        # Boundary move (moving p1 up) succeeds and keeps order
        r_bound = self.client_owner.post(
            f"/api/v1/trips/{self.trip.pk}/places/{p1}/move",
            data=json.dumps({"direction": "up"}),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=self.csrf,
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        )
        self.assertEqual(r_bound.status_code, 200)

        # Adding new place appends to end of manual order
        p4 = self._create_place("Утренний кофе", "2026-12-10", "08:00")

        detail = self.client_owner.get(f"/api/v1/trips/{self.trip.pk}?viewerTz=Europe/Moscow")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(
            [p["id"] for p in detail.json()["places"]],
            [p1, p3, p2, p4],
        )

    def test_patch_and_delete_place_and_isolation(self):
        p1 = self._create_place("Британский музей", "2026-12-10", "10:00", "12:00")
        p2 = self._create_place("Тауэрский мост", "2026-12-11", "11:00", "12:30")

        edit_page = self.client_owner.get(f"/trips/{self.trip.pk}/places/{p1}/edit/")
        self.assertEqual(edit_page.status_code, 200)

        r_patch = self.client_owner.patch(
            f"/api/v1/trips/{self.trip.pk}/places/{p1}",
            data=json.dumps(
                {
                    "title": "Британский музей (обновлён)",
                    "date": "2026-12-10",
                    "startTime": "10:30",
                    "endTime": "12:00",
                    "timeZone": "Europe/London",
                }
            ),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=self.csrf,
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        )
        self.assertEqual(r_patch.status_code, 200)
        self.assertEqual(Place.objects.get(pk=p1).title, "Британский музей (обновлён)")

        r_del = self.client_owner.delete(
            f"/api/v1/trips/{self.trip.pk}/places/{p1}",
            HTTP_X_CSRFTOKEN=self.csrf,
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        )
        self.assertEqual(r_del.status_code, 200)
        self.assertFalse(Place.objects.filter(pk=p1).exists())
        self.assertTrue(Place.objects.filter(pk=p2).exists())

        # Non-owner gets 404 trip_not_found
        other_client = Client(enforce_csrf_checks=True)
        other_client.force_login(self.other)
        other_client.get("/trips/new/")
        other_csrf = other_client.cookies["csrftoken"].value
        r_other = other_client.delete(
            f"/api/v1/trips/{self.trip.pk}/places/{p2}",
            HTTP_X_CSRFTOKEN=other_csrf,
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        )
        self.assertEqual(r_other.status_code, 404)
        self.assertEqual(r_other.json()["error"]["code"], "trip_not_found")
