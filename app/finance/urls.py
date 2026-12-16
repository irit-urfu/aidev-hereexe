from django.urls import path

from . import views

urlpatterns = [
    path("trips/<str:trip_id>/budget/", views.trip_budget_page, name="trip-budget-page"),
    path("trips/<str:trip_id>/expenses/new/", views.expense_create_page, name="expense-create-page"),
    path("trips/<str:trip_id>/expenses/<str:expense_id>/edit/", views.expense_edit_page, name="expense-edit-page"),
    path("api/v1/trips/<str:trip_id>/budget", views.trip_budget_api, name="api-trip-budget"),
    path("api/v1/trips/<str:trip_id>/expenses", views.expenses_collection_api, name="api-expenses"),
    path("api/v1/trips/<str:trip_id>/expenses/<str:expense_id>", views.expense_item_api, name="api-expense-item"),
]
