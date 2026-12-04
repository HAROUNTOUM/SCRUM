"""Presentation helpers: French labels for internal codes, human-readable durations."""
from django import template

register = template.Library()

SCAN_CODES = {
    "opened": "Séance ouverte",
    "already_open": "Déjà ouverte",
    "present": "Présent",
    "duplicate": "Doublon",
    "unknown_card": "Carte inconnue",
    "inactive_card": "Carte désactivée",
    "session_not_open": "Séance non ouverte",
    "wrong_group": "Mauvais groupe",
    "no_session": "Aucune séance",
    "session_cancelled": "Séance annulée",
    "not_allowed": "Profil non autorisé",
}

AUDIT_ACTIONS = {
    "session_closed": "Séance clôturée",
    "session_cancelled": "Séance annulée",
    "makeup_created": "Rattrapage programmé",
    "attendance_corrected": "Présence corrigée",
    "attendance_justified": "Absence justifiée",
    "justification_decided": "Justificatif traité",
}

STATUS_WORDS = {
    "open": "ouverte", "closed": "réalisée", "scheduled": "programmée", "cancelled": "annulée", "missed": "non tenue",
    "present": "présent", "absent": "absent", "justified": "justifié", "pending": "en attente",
    "accepted": "acceptée", "refused": "refusée", "none": "—",
}


@register.filter
def scan_label(code: str) -> str:
    return SCAN_CODES.get(code, code)


@register.filter
def action_label(code: str) -> str:
    return AUDIT_ACTIONS.get(code, code)


@register.filter
def status_word(value: str) -> str:
    return STATUS_WORDS.get(value, value)


@register.filter
def hours(value) -> str:
    """2.0 -> '2 h', 23.333 -> '23 h 20', -3.5 -> '−3 h 30'."""
    try:
        total_minutes = round(float(value) * 60)
    except (TypeError, ValueError):
        return ""
    sign = "−" if total_minutes < 0 else ""
    h, m = divmod(abs(total_minutes), 60)
    return f"{sign}{h} h {m:02d}" if m else f"{sign}{h} h"
