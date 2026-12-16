from datetime import date
import json
import uuid

from django.contrib.auth import get_user_model
from django.test import Client, TestCase

from finance.models import Expense
from trips.models import Trip

User = get_user_model()


class ExpenseTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            email="exp@example.com",
            password="password123",
        )
        self.other = User.objects.create_user(
            email="other_exp@example.com",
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
        self.client_owner.get(f"/trips/{self.trip.pk}/budget/")
        self.csrf = self.client_owner.cookies["csrftoken"].value

    def _add_expense(self, title, amount_kop, category):
        return self.client_owner.post(
            f"/api/v1/trips/{self.trip.pk}/expenses",
            data=json.dumps(
                {
                    "title": title,
                    "amountKop": amount_kop,
                    "category": category,
                }
            ),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=self.csrf,
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        )

    def test_expenses_k1_k2_k3_and_crud(self):
        create_page = self.client_owner.get(f"/trips/{self.trip.pk}/expenses/new/")
        self.assertEqual(create_page.status_code, 200)

        # К-1: 45 000 + 8 000 + 12 000 = 65 000 ₽, remaining 35 000 ₽
        r1 = self._add_expense("Отель", "4500000", "lodging")
        r2 = self._add_expense("Еда", "800000", "food")
        r3 = self._add_expense("Билеты", "1200000", "transport")
        self.assertEqual(r1.status_code, 201)
        self.assertEqual(r2.status_code, 201)
        self.assertEqual(r3.status_code, 201)
        e1_id = r1.json()["id"]

        d1 = self.client_owner.get(f"/api/v1/trips/{self.trip.pk}?viewerTz=Europe/Moscow")
        self.assertEqual(d1.status_code, 200)
        body1 = d1.json()
        self.assertEqual(body1["spentKop"], "6500000")
        self.assertEqual(body1["remainingKop"], "3500000")
        self.assertEqual(body1["overKop"], "0")
        self.assertEqual(len(body1["expenses"]), 3)

        # К-2: + 40 000 ₽ -> 105 000 ₽, remaining -5 000 ₽, over 5 000 ₽
        r4 = self._add_expense("Дополнительные расходы", "4000000", "other")
        self.assertEqual(r4.status_code, 201)
        e4_id = r4.json()["id"]

        d2 = self.client_owner.get(f"/api/v1/trips/{self.trip.pk}?viewerTz=Europe/Moscow").json()
        self.assertEqual(d2["spentKop"], "10500000")
        self.assertEqual(d2["remainingKop"], "-500000")
        self.assertEqual(d2["overKop"], "500000")

        # List also reflects spentKop
        lst = self.client_owner.get("/api/v1/trips?viewerTz=Europe/Moscow").json()["trips"]
        self.assertEqual(lst[0]["spentKop"], "10500000")

        # Edit and delete expense
        edit_page = self.client_owner.get(f"/trips/{self.trip.pk}/expenses/{e1_id}/edit/")
        self.assertEqual(edit_page.status_code, 200)

        r_patch = self.client_owner.patch(
            f"/api/v1/trips/{self.trip.pk}/expenses/{e4_id}",
            data=json.dumps(
                {
                    "title": "Сувениры",
                    "amountKop": "1000000000",
                    "category": "entertainment",
                }
            ),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=self.csrf,
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        )
        self.assertEqual(r_patch.status_code, 200)
        self.assertEqual(Expense.objects.get(pk=e4_id).amount_kop, 1000000000)

        r_del = self.client_owner.delete(
            f"/api/v1/trips/{self.trip.pk}/expenses/{e4_id}",
            HTTP_X_CSRFTOKEN=self.csrf,
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        )
        self.assertEqual(r_del.status_code, 200)
        self.assertFalse(Expense.objects.filter(pk=e4_id).exists())

    def test_expense_validation_boundaries_and_isolation(self):
        for payload, field in [
            ({"title": "", "amountKop": "100", "category": "food"}, "title"),
            ({"title": "Кофе", "amountKop": "0", "category": "food"}, "amountKop"),
            ({"title": "Яхта", "amountKop": "1000000001", "category": "other"}, "amountKop"),
            ({"title": "Кофе", "amountKop": "12.34", "category": "food"}, "amountKop"),
            ({"title": "Кофе", "amountKop": "100", "category": "unknown"}, "category"),
        ]:
            with self.subTest(field=field, payload=payload):
                r = self._add_expense(payload["title"], payload["amountKop"], payload["category"])
                self.assertEqual(r.status_code, 422)
                self.assertIn(field, r.json()["error"]["fields"])

        other_client = Client(enforce_csrf_checks=True)
        other_client.force_login(self.other)
        other_client.get("/trips/new/")
        other_csrf = other_client.cookies["csrftoken"].value
        r_other = other_client.post(
            f"/api/v1/trips/{self.trip.pk}/expenses",
            data=json.dumps({"title": "Чужой", "amountKop": "100", "category": "food"}),
            content_type="application/json",
            HTTP_X_CSRFTOKEN=other_csrf,
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        )
        self.assertEqual(r_other.status_code, 404)
        self.assertEqual(r_other.json()["error"]["code"], "trip_not_found")
