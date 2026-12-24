"""Request/response conventions of /api/v1/ (docs/charte-api.md): bearer auth, error envelope, cursors."""
from __future__ import annotations

import base64
import binascii
import json
from collections.abc import Callable, Iterable
from functools import wraps

from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Q, QuerySet
from django.http import Http404, HttpRequest, HttpResponseBase, JsonResponse
from django.views.decorators.csrf import csrf_exempt

from . import tokens

PAGE_SIZE = 30
ROLE_CHECKS: dict[str, Callable] = {
    "student": lambda u: u.is_student and hasattr(u, "student"),
    "teacher": lambda u: u.is_teacher,
    "admin": lambda u: u.is_admin_role,
}


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, details: list | None = None):
        super().__init__(message)
        self.status, self.code, self.message, self.details = status, code, message, details or []


def error_response(status: int, code: str, message: str, details: list | None = None) -> JsonResponse:
    return JsonResponse({"error": {"code": code, "message": message, "details": details or []}}, status=status)


def _authenticate(request: HttpRequest) -> None:
    scheme, _, token = request.headers.get("Authorization", "").partition(" ")
    row = tokens.find(token.strip()) if scheme.lower() == "bearer" and token.strip() else None
    if row is None:
        raise ApiError(401, "unauthorized", "Session expirée. Reconnectez-vous.")
    request.user, request.api_token = row.user, row


def endpoint(*methods: str, role: str | None = None, public: bool = False):
    """JSON endpoint. CSRF does not apply: the session cookie is never read, only the bearer token."""

    def decorator(view):
        @csrf_exempt
        @wraps(view)
        def wrapper(request: HttpRequest, *args, **kwargs) -> HttpResponseBase:
            try:
                if request.method not in methods:
                    raise ApiError(405, "method_not_allowed", "Méthode non autorisée.")
                if not public:
                    _authenticate(request)
                    if role and not ROLE_CHECKS[role](request.user):
                        raise ApiError(403, "forbidden", "Accès refusé.")
                result = view(request, *args, **kwargs)
            except ApiError as exc:
                return error_response(exc.status, exc.code, exc.message, exc.details)
            except PermissionDenied:
                return error_response(403, "forbidden", "Accès refusé.")
            except Http404:
                return error_response(404, "not_found", "Ressource introuvable.")
            response = result if isinstance(result, HttpResponseBase) else JsonResponse(result)
            response["Cache-Control"] = "no-store"
            return response

        return wrapper

    return decorator


def json_body(request: HttpRequest) -> dict:
    try:
        data = json.loads(request.body or b"{}")
    except (ValueError, UnicodeDecodeError) as exc:
        raise ApiError(400, "bad_request", "Requête invalide.") from exc
    if not isinstance(data, dict):
        raise ApiError(400, "bad_request", "Requête invalide.")
    return data


def text(data: dict, key: str) -> str:
    value = data.get(key, "")
    return value.strip() if isinstance(value, str) else ""


def validated(form) -> dict:
    """Clean data of a Django form, or a 422 listing each faulty field."""
    if form.is_valid():
        return form.cleaned_data
    raise form_error(form)


def form_error(form) -> ApiError:
    details = [
        {"field": "" if field == "__all__" else field, "message": e["message"], "code": e["code"] or "invalid"}
        for field, errors in form.errors.get_json_data().items() for e in errors
    ]
    return ApiError(422, "validation_error", details[0]["message"] if details else "Requête invalide.", details)


def _decode_cursor(raw: str, size: int) -> list:
    try:
        values = json.loads(base64.urlsafe_b64decode(raw.encode()))
    except (binascii.Error, ValueError) as exc:
        raise ApiError(400, "bad_request", "Curseur invalide.") from exc
    if not isinstance(values, list) or len(values) != size:
        raise ApiError(400, "bad_request", "Curseur invalide.")
    return values


def _encode_cursor(values: Iterable) -> str:
    return base64.urlsafe_b64encode(json.dumps([str(v) for v in values]).encode()).decode()


def _lookup(row, path: str):
    for part in path.split("__"):
        row = getattr(row, part)
    return row


def paginate(request: HttpRequest, qs: QuerySet, fields: tuple[str, ...], serialize: Callable) -> dict:
    """Newest first, keyset on `fields` (the last one must be unique): stable while rows are added."""
    raw = request.GET.get("cursor", "")
    if raw:
        values = _decode_cursor(raw, len(fields))
        condition, equal = Q(), Q()
        for field, value in zip(fields, values, strict=True):
            condition |= equal & Q(**{f"{field}__lt": value})
            equal &= Q(**{field: value})
        try:
            qs = qs.filter(condition)
        except (ValidationError, ValueError, TypeError) as exc:
            raise ApiError(400, "bad_request", "Curseur invalide.") from exc
    rows = list(qs.order_by(*(f"-{f}" for f in fields))[: PAGE_SIZE + 1])
    page = rows[:PAGE_SIZE]
    more = len(rows) > PAGE_SIZE
    return {
        "items": [serialize(r) for r in page],
        "next_cursor": _encode_cursor(_lookup(page[-1], f) for f in fields) if more else None,
    }


def paginate_list(request: HttpRequest, rows: list, serialize: Callable) -> dict:
    """Same envelope for computed reports, which have no key to resume from."""
    raw = request.GET.get("cursor", "")
    try:
        start = max(int(_decode_cursor(raw, 1)[0]), 0) if raw else 0
    except (ValueError, TypeError) as exc:
        raise ApiError(400, "bad_request", "Curseur invalide.") from exc
    end = start + PAGE_SIZE
    return {
        "items": [serialize(r) for r in rows[start:end]],
        "next_cursor": _encode_cursor([end]) if end < len(rows) else None,
    }
