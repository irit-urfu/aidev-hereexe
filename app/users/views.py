from datetime import date, time
import json
from zoneinfo import ZoneInfo

from django.conf import settings
from django.contrib.auth import authenticate, login as start_session, logout as end_session
from django.db import IntegrityError, transaction
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt, csrf_protect
from django.views.decorators.http import require_GET, require_POST
from psycopg.errors import UniqueViolation

from .access import AuthenticationRequired, require_actor
from .credentials import EMAIL_TAKEN, normalize_email, registration_errors, valid_email
from .models import User


def api_error(status, code, message, fields=None):
    error = {"code": code, "message": message}
    if fields:
        error["fields"] = fields
    return JsonResponse({"error": error}, status=status)


def reject_non_json_constant(value):
    raise ValueError(f"{value} is not a JSON constant")


def json_object(request):
    try:
        data = json.loads(request.body.decode("utf-8"), parse_constant=reject_non_json_constant)
        if not isinstance(data, dict):
            return None
        # JSON escapes can introduce unpaired surrogates after UTF-8 decoding.
        json.dumps(data, ensure_ascii=False).encode("utf-8")
    except (ValueError, RecursionError):
        return None
    return data


def bad_request():
    return api_error(400, "bad_request", "Некорректный запрос")


def auth_post(view):
    # Check the method first, then apply CSRF protection to every accepted POST.
    return csrf_exempt(require_POST(csrf_protect(never_cache(view))))


@require_GET
def registration_page(request):
    return render(
        request,
        "users/registration.html",
        {"demo_login_enabled": settings.DEMO_LOGIN_ENABLED},
    )


@require_GET
def login_page(request):
    return render(
        request,
        "users/login.html",
        {"demo_login_enabled": settings.DEMO_LOGIN_ENABLED},
    )


class DemoAccountConflict(Exception):
    pass


@auth_post
def register(request):
    data = json_object(request)
    if data is None:
        return bad_request()

    raw_email = data.get("email")
    email = normalize_email(raw_email) if isinstance(raw_email, str) else ""
    password = data.get("password")
    fields = registration_errors(email, password)
    if fields:
        if "email" in fields:
            return api_error(422, "invalid_email", fields["email"], fields)
        return api_error(422, "password_too_short", fields["password"], fields)

    if settings.DEMO_LOGIN_ENABLED and email == normalize_email(settings.DEMO_USER_EMAIL):
        return api_error(422, "email_taken", EMAIL_TAKEN, {"email": EMAIL_TAKEN})

    try:
        with transaction.atomic():
            user = User.objects.create_user(email, password)
    except IntegrityError as error:
        if isinstance(error.__cause__, UniqueViolation) and User.objects.filter(email=email).exists():
            return api_error(422, "email_taken", EMAIL_TAKEN, {"email": EMAIL_TAKEN})
        raise
    return JsonResponse({"id": user.pk}, status=201)


def csrf_failure(request, reason=""):
    return api_error(403, "csrf_failed", "Запрос отклонён")


@require_GET
@never_cache
def index(request):
    try:
        require_actor(request)
    except AuthenticationRequired:
        return redirect("login-page")
    return redirect("trips-page")


@require_GET
@never_cache
def welcome_page(request):
    return render(
        request,
        "users/landing.html",
        {
            "is_authenticated": request.user.is_authenticated,
            "demo_login_enabled": settings.DEMO_LOGIN_ENABLED,
        },
    )


def _ensure_demo_user():
    from finance.models import Expense
    from itinerary.models import Place
    from itinerary.timezone_utils import resolve_local_datetime
    from trips.models import Trip

    demo_email = normalize_email(settings.DEMO_USER_EMAIL)
    with transaction.atomic():
        demo_user = User.objects.select_for_update().filter(email=demo_email).first()
        if demo_user is None:
            try:
                with transaction.atomic():
                    demo_user = User(email=demo_email)
                    demo_user.set_unusable_password()
                    demo_user.save()
                demo_user = User.objects.select_for_update().get(pk=demo_user.pk)
            except IntegrityError:
                demo_user = User.objects.select_for_update().get(email=demo_email)

        if demo_user.has_usable_password():
            raise DemoAccountConflict

        if Trip.objects.filter(owner_id=demo_user.pk).exists():
            return demo_user

        trip = Trip.objects.create(
            owner=demo_user,
            title="Лондон",
            start_date=date(2026, 12, 10),
            end_date=date(2026, 12, 13),
            description="Музеи и прогулки по городу",
            budget_kop=10_000_000,
            manual_order=False,
        )
        london_tz = ZoneInfo("Europe/London")
        for title, d, st, et in [
            ("Британский музей", date(2026, 12, 10), time(10, 0), time(12, 0)),
            ("Тауэрский мост", date(2026, 12, 11), time(11, 0), time(12, 0)),
            ("Гайд-парк", date(2026, 12, 12), time(10, 0), None),
        ]:
            s_utc, s_off = resolve_local_datetime(d, st, london_tz, "startOffsetMinutes")
            e_utc, e_off = (
                resolve_local_datetime(d, et, london_tz, "endOffsetMinutes")
                if et is not None
                else (None, None)
            )
            Place.objects.create(
                trip=trip,
                title=title,
                local_date=d,
                local_start_time=st,
                local_end_time=et,
                timezone="Europe/London",
                start_offset_minutes=s_off,
                end_offset_minutes=e_off,
                start_at_utc=s_utc,
                end_at_utc=e_utc,
            )
        for title, amount_kop, category in [
            ("Отель", 4_500_000, "lodging"),
            ("Поездки по городу", 800_000, "transport"),
            ("Питание", 1_200_000, "food"),
        ]:
            Expense.objects.create(
                trip=trip,
                title=title,
                amount_kop=amount_kop,
                category=category,
            )
        return demo_user


@auth_post
def demo_login(request):
    if not settings.DEMO_LOGIN_ENABLED:
        return api_error(404, "demo_disabled", "Демо-режим отключён")

    try:
        user = _ensure_demo_user()
    except DemoAccountConflict:
        return api_error(
            409,
            "demo_account_conflict",
            "Демо-вход недоступен: указанный email занят обычной учётной записью",
        )
    start_session(request, user, backend="django.contrib.auth.backends.ModelBackend")
    return JsonResponse({"id": user.pk, "redirect": "/trips/"})


@require_GET
@never_cache
def trips_page(request):
    try:
        require_actor(request)
    except AuthenticationRequired:
        return redirect("login-page")
    return render(request, "users/trips.html")


@auth_post
def login(request):
    data = json_object(request)
    if data is None:
        return bad_request()

    raw_email = data.get("email")
    email = normalize_email(raw_email) if isinstance(raw_email, str) else ""
    password = data.get("password")
    if valid_email(email) and isinstance(password, str):
        user = authenticate(request, email=email, password=password)
        if user is not None:
            start_session(request, user)
            return JsonResponse({"id": user.pk})
    return api_error(401, "invalid_credentials", "Неверный email или пароль")


@auth_post
def logout(request):
    try:
        require_actor(request)
    except AuthenticationRequired:
        return api_error(401, "auth_required", "Войдите в аккаунт")

    if json_object(request) != {}:
        return bad_request()

    end_session(request)
    return HttpResponse(status=204)
