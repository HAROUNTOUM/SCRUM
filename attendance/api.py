"""Reader endpoint: POST /api/scan/ with header X-Reader-Token and JSON {"uid": "..."}."""
import json

from django.conf import settings
from django.core.cache import cache
from django.http import HttpRequest, JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from academics.models import Reader

from .scanning import process_scan

MAX_BODY_BYTES = 2048
MAX_UID_LENGTH = 64


def _error(code: str, message: str, status: int) -> JsonResponse:
    return JsonResponse(
        {"error": {"code": code, "message": message, "details": []}},
        status=status,
    )


def _rate_limited(reader_id: int) -> bool:
    key = f"api-scan:{reader_id}"
    cache.add(key, 0, settings.API_SCAN_RATE_WINDOW)
    try:
        attempts = cache.incr(key)
    except ValueError:  # expired between add and incr
        cache.set(key, 1, settings.API_SCAN_RATE_WINDOW)
        attempts = 1
    return attempts > settings.API_SCAN_RATE_LIMIT


def _extract_uid(request: HttpRequest) -> str | None:
    if len(request.body) > MAX_BODY_BYTES:
        return None
    if request.content_type == "application/json":
        try:
            data = json.loads(request.body or b"{}")
        except (ValueError, UnicodeDecodeError):
            return None
        uid = data.get("uid") if isinstance(data, dict) else None
    else:
        uid = request.POST.get("uid")
    if not isinstance(uid, str) or not uid.strip() or len(uid) > MAX_UID_LENGTH:
        return None
    return uid


@csrf_exempt  # machine client authenticated by device token, no browser session
@require_POST
def scan(request: HttpRequest) -> JsonResponse:
    token = request.headers.get("X-Reader-Token", "")
    if not token or len(token) > 128:
        return _error("invalid_reader", "Jeton de lecteur invalide.", 401)
    reader = Reader.objects.filter(token=token, active=True).only("pk").first()
    if reader is None:
        return _error("invalid_reader", "Jeton de lecteur invalide.", 401)
    if _rate_limited(reader.pk):
        return _error("rate_limited", "Trop de requêtes. Réessayez plus tard.", 429)
    try:
        declared = int(request.META.get("CONTENT_LENGTH") or 0)
    except ValueError:
        declared = MAX_BODY_BYTES + 1
    if declared > MAX_BODY_BYTES:
        return _error("bad_request", "Requête invalide.", 400)
    uid = _extract_uid(request)
    if uid is None:
        return _error("bad_request", "Requête invalide.", 400)
    result = process_scan(token, uid)
    if result.code == "invalid_reader":
        status = 401
    else:
        status = 200 if result.ok else 422
    if status >= 400:
        return _error(result.code, result.message, status)
    return JsonResponse(
        {"ok": result.ok, "code": result.code, "message": result.message, "late": result.late}, status=status
    )
