from functools import wraps
import json
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt, csrf_protect
from django.views.decorators.http import require_http_methods

from saving.services import KeyReusedError, commit, make_fingerprint, parse_idempotency_key
from users.access import AuthenticationRequired, require_actor


def api_error(status, code, message, fields=None, options=None):
    error = {"code": code, "message": message}
    if fields:
        error["fields"] = fields
    if options:
        error["options"] = options
    return JsonResponse({"error": error}, status=status)


def _reject_non_json_constant(value):
    raise ValueError(f"{value} is not a JSON constant")


def json_object(request):
    """Parse UTF-8 JSON object from request body, rejecting constants and unpaired surrogates."""
    try:
        data = json.loads(
            request.body.decode("utf-8"),
            parse_constant=_reject_non_json_constant,
        )
        if not isinstance(data, dict):
            return None
        json.dumps(data, ensure_ascii=False).encode("utf-8")
    except (ValueError, RecursionError):
        return None
    return data


def bad_request(message="Некорректный запрос"):
    return api_error(400, "bad_request", message)


def auth_required_error():
    return api_error(401, "auth_required", "Требуется авторизация")


def parse_viewer_tz(request):
    """Validate required viewerTz query parameter as an IANA timezone."""
    tz_name = request.GET.get("viewerTz", "").strip()
    if not tz_name:
        return None
    try:
        return ZoneInfo(tz_name)
    except (ZoneInfoNotFoundError, ValueError):
        return None


def protected_endpoint(methods):
    """Enforce allowed HTTP methods, CSRF on mutations, no-store, and authenticated actor."""
    is_read_only = all(m in ("GET", "HEAD", "OPTIONS") for m in methods)

    def decorator(view):
        @wraps(view)
        def inner(request, *args, **kwargs):
            try:
                actor_id = require_actor(request)
            except AuthenticationRequired:
                return auth_required_error()
            return view(request, actor_id, *args, **kwargs)

        wrapped = never_cache(inner)
        if not is_read_only:
            wrapped = csrf_protect(wrapped)
        return csrf_exempt(require_http_methods(methods)(wrapped))

    return decorator


def execute_idempotent_write(request, actor_id, operation):
    """Validate Idempotency-Key and run operation inside saving.commit."""
    key = parse_idempotency_key(request.headers.get("Idempotency-Key"))
    if key is None:
        return bad_request()

    fingerprint = make_fingerprint(request.method, request.path, request.body)
    try:
        receipt = commit(actor_id, key, operation, fingerprint)
    except KeyReusedError:
        return api_error(
            409,
            "key_reused",
            "Результат сохранения неизвестен. Повторите запрос",
        )
    return JsonResponse({"id": str(receipt.result_id)}, status=receipt.status)
