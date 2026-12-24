"""Run separately with: python app/manage.py test viewer.tests.category_total"""
from io import StringIO
import os
import secrets

from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.core.management import call_command
from playwright.sync_api import expect, sync_playwright

from finance.models import Expense
from trips.models import Trip


class CategoryTotalTests(StaticLiveServerTestCase):
    def setUp(self):
        self.password = secrets.token_hex(16)
        call_command("seed_demo", password=self.password, stdout=StringIO())
        self.trip = Trip.objects.get(title="Лондон")

    def open_trip(self):
        driver = sync_playwright().start()
        self.addCleanup(driver.stop)
        browser = driver.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        self.addCleanup(browser.close)
        self.page = browser.new_page()
        self.page.set_default_timeout(8000)
        self.page.goto(self.live_server_url + "/login/")
        self.page.fill("#id_email", "traveler@example.com")
        self.page.fill("#id_password", self.password)
        self.page.click("button[type=submit]")
        self.page.wait_for_url("**/trips/")
        self.page.get_by_role("link", name="Лондон").first.click()
        self.page.wait_for_selector(".expense-item")
        self.total = self.page.locator("#expenses-list").get_by_text("Итого по категории", exact=False)

    def select(self, category):
        self.page.click(f'[data-cat-filter="{category}"]')

    def check_total(self, amount):
        expect(self.total).to_have_text(f"Итого по категории: {amount} ₽", timeout=2000)

    def test_add_switch_edit_delete(self):
        self.open_trip()
        self.select("food")
        self.check_total("12 000,00")
        self.page.locator('a[href$="/expenses/new/"]').first.click()
        self.page.fill("#id_title", "Обед")
        self.page.fill("#id_amount", "350,50")
        self.page.select_option("#id_category", "food")
        self.page.click("#expense-submit")
        self.page.wait_for_selector(".expense-item")
        self.select("food")
        self.check_total("12 350,50")
        self.select("transport")
        self.check_total("8 000,00")
        expect(self.page.locator("#spent-value")).to_have_text("65 350,50 ₽")
        expect(self.page.locator("#remaining-value")).to_have_text("34 649,50 ₽")
        self.select("all")
        expect(self.total).to_have_count(0)
        expect(self.page.locator(".expense-item")).to_have_count(4)
        lunch = self.page.locator(".expense-item").filter(has_text="Обед")
        lunch.get_by_role("link").click()
        self.page.fill("#id_amount", "0,01")
        self.page.click("#expense-submit")
        self.page.wait_for_selector(".expense-item")
        self.select("food")
        self.check_total("12 000,01")
        lunch.get_by_role("button", name="Удалить").click()
        self.page.click("#action-dialog-confirm")
        self.check_total("12 000,00")
        expect(lunch).to_have_count(0)

    def test_empty_category_and_no_budget(self):
        self.trip.budget_kop = None
        self.trip.save()
        Expense.objects.create(trip=self.trip, title="Чай", category="other", amount_kop=1)
        self.open_trip()
        self.select("other")
        self.check_total("0,01")
        self.select("entertainment")
        expect(self.total).to_have_count(0)
        expect(self.page.locator("#expenses-list")).to_have_text("В этой категории расходов нет")

    def test_failed_delete_keeps_total(self):
        self.open_trip()
        self.select("food")
        self.page.route("**/expenses/*", lambda route: route.fulfill(status=503))
        self.page.locator(".expense-item button").click()
        self.page.click("#action-dialog-confirm")
        expect(self.page.locator("#action-dialog-error")).to_be_visible()
        self.page.click("#action-dialog-cancel")
        expect(self.page.locator(".expense-item")).to_have_count(1)
        self.check_total("12 000,00")

    def test_filter_keeps_trip_totals_and_warning(self):
        self.trip.budget_kop = 6_000_000
        self.trip.save()
        self.open_trip()
        requests = []
        self.page.on("request", lambda request: requests.append(request.url))
        for width in (320, 375, 768, 1280, 1920):
            with self.subTest(width=width):
                self.page.set_viewport_size({"width": width, "height": 900})
                self.select("transport")
                expect(self.page.locator("#spent-value")).to_have_text("65 000,00 ₽")
                expect(self.page.locator("#remaining-value")).to_have_text("−5 000,00 ₽")
                expect(self.page.locator("#overbudget-warning")).to_be_visible()
                self.assertTrue(self.page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
                self.check_total("8 000,00")
                self.select("all")
        self.assertFalse([url for url in requests if "/api/" in url])

    def test_other_owner_cannot_read_expenses(self):
        other = Trip.objects.get(title="Чужая поездка").owner
        self.client.force_login(other)
        for _ in range(3):
            response = self.client.get(f"/api/v1/trips/{self.trip.pk}?viewerTz=UTC")
            self.assertEqual(response.status_code, 404)
            self.assertNotContains(response, "amountKop", status_code=404)
