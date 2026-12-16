from datetime import date
import uuid

from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings

from finance.models import Expense
from trips.models import Trip

User = get_user_model()


class UiAcceptanceTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user(
            email="ui-owner@example.com",
            password="password123",
        )
        self.other = User.objects.create_user(
            email="ui-other@example.com",
            password="password123",
        )
        self.trip = Trip.objects.create(
            owner=self.owner,
            title="Лондон",
            start_date=date(2026, 12, 10),
            end_date=date(2026, 12, 13),
            budget_kop=10_000_000,
        )
        self.expense = Expense.objects.create(
            trip=self.trip,
            title="Отель",
            amount_kop=4_500_000,
            category="lodging",
        )
        self.client_owner = Client()
        self.client_owner.force_login(self.owner)

    def test_list_and_detail_have_exact_loading_and_empty_states(self):
        list_page = self.client_owner.get("/trips/")
        self.assertEqual(list_page.status_code, 200)
        self.assertContains(list_page, "Загружаем поездки…")
        self.assertContains(list_page, 'id="trips-count"')
        self.assertContains(list_page, "Главная")
        self.assertContains(list_page, "Меню")

        detail_page = self.client_owner.get(f"/trips/{self.trip.pk}/")
        self.assertEqual(detail_page.status_code, 200)
        self.assertContains(detail_page, "Загружаем поездку…")
        self.assertContains(detail_page, "В маршруте пока нет мест")
        self.assertContains(detail_page, 'id="action-dialog"')
        self.assertContains(detail_page, "Удаляем…")
        self.assertContains(detail_page, "Не удалось удалить. Повторите попытку")
        self.assertContains(detail_page, "Повторить")

    def test_expense_forms_include_live_overbudget_preview_context(self):
        create_page = self.client_owner.get(f"/trips/{self.trip.pk}/expenses/new/")
        self.assertEqual(create_page.status_code, 200)
        self.assertContains(create_page, 'data-budget-kop="10000000"')
        self.assertContains(create_page, 'data-spent-kop="4500000"')
        self.assertContains(create_page, 'data-original-amount-kop="0"')
        self.assertContains(create_page, 'id="expense-overbudget-warning"')

        edit_page = self.client_owner.get(
            f"/trips/{self.trip.pk}/expenses/{self.expense.pk}/edit/"
        )
        self.assertEqual(edit_page.status_code, 200)
        self.assertContains(edit_page, 'data-original-amount-kop="4500000"')

    def test_unsaved_changes_dialog_is_shared_by_forms(self):
        response = self.client_owner.get("/trips/new/")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="unsaved-changes-dialog"')
        self.assertContains(response, "Есть несохранённые изменения")
        self.assertContains(response, "Остаться")
        self.assertContains(response, "Выйти без сохранения")

    @override_settings(DEBUG=False)
    def test_html_trip_not_found_is_identical_for_foreign_and_missing_ids(self):
        foreign = Trip.objects.create(
            owner=self.other,
            title="Секретная поездка",
            start_date=date(2026, 12, 10),
            end_date=date(2026, 12, 13),
            description="Секретные сведения",
            budget_kop=999,
        )
        foreign_page = self.client_owner.get(f"/trips/{foreign.pk}/")
        missing_page = self.client_owner.get(f"/trips/{uuid.uuid4()}/")
        self.assertEqual(foreign_page.status_code, 404)
        self.assertEqual(missing_page.status_code, 404)
        self.assertEqual(foreign_page.content, missing_page.content)
        self.assertContains(foreign_page, "Поездка не найдена", status_code=404)
        self.assertContains(foreign_page, "К моим поездкам", status_code=404)
        self.assertNotContains(foreign_page, "Секретная поездка", status_code=404)
        self.assertNotContains(foreign_page, "Секретные сведения", status_code=404)
