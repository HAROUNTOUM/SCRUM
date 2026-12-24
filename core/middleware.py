from django.conf import settings
from django.http import JsonResponse
from django.utils.csp import CSP


class GatewayMiddleware:
    """Normalize API errors and allow the Django admin's required inline scripts."""

    ERROR_MESSAGES = {
        400: ("bad_request", "Requête invalide."),
        401: ("unauthorized", "Authentification requise."),
        403: ("forbidden", "Accès refusé."),
        404: ("not_found", "Ressource introuvable."),
        405: ("method_not_allowed", "Méthode non autorisée."),
        413: ("bad_request", "Requête trop volumineuse."),
        429: ("rate_limited", "Trop de requêtes. Réessayez plus tard."),
        500: ("internal_error", "Une erreur interne est survenue."),
    }

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        return self.process_response(request, response)

    def process_exception(self, request, exception):
        if request.path.startswith("/api/"):
            return self._error(500)
        return None

    def process_response(self, request, response):
        if request.path.startswith("/admin/"):
            response._csp_config = {
                **settings.SECURE_CSP,
                "script-src": [CSP.SELF, CSP.UNSAFE_INLINE],
            }
        if request.path.startswith("/api/") and response.status_code >= 400:
            if response.get("Content-Type", "").startswith("application/json"):
                return response
            return self._error(response.status_code)
        return response

    @classmethod
    def _error(cls, status):
        code, message = cls.ERROR_MESSAGES.get(
            status, ("request_failed", "La requête n'a pas pu être traitée.")
        )
        return JsonResponse(
            {"error": {"code": code, "message": message, "details": []}},
            status=status,
        )
