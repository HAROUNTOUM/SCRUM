# Charte d'API — Registre M1

Statut : validée au Sprint 1 ; opérationnelle au Sprint 2.

## Format et conventions
- JSON UTF-8 ; dates et horodatages ISO 8601 (fuseau de l'établissement).
- Ressources au pluriel en `kebab-case` sous `/api/` ; pagination par curseur sur les collections.
- Aucune donnée sensible dans les réponses d'erreur ni dans les journaux.

## Authentification
| Surface | Mécanisme |
|---|---|
| Interface Web | Session OAuth Google `@estin.dz` (`allauth`) + CSRF sur les écritures |
| Lecteurs RFID | En-tête `X-Reader-Token` (ADR-004) |
| Administration de secours | `/admin/` réservé au super-administrateur |

## Codes de statut
`200` lecture · `201` création · `204` suppression · `400` requête mal formée ·
`401` identité absente ou jeton invalide · `403` rôle insuffisant · `404` ressource absente ·
`409` conflit métier · `422` validation métier · `429` limitation de débit.

## Enveloppe d'erreur
```json
{
  "error": {
    "code": "validation_error",
    "message": "Requête invalide",
    "details": [{"field": "uid", "message": "UID manquant", "code": "required"}]
  }
}
```
Aucune trace d'exception ni requête SQL n'est exposée au client.

## Contrat du pointage lecteur
```
POST /api/scan/
X-Reader-Token: <jeton du lecteur>
Content-Type: application/json
{"uid": "04A1B2C3"}
```
- `200` `{"ok": true, "code": "present | late | session_opened | session_closed", ...}`
- `422` refus métier : carte inconnue ou désactivée, hors groupe, doublon, séance non ouverte,
  salle ou horaire incohérent (motif structuré dans `code`).
- `401` jeton invalide ou absent · `400` corps JSON mal formé.

Le serveur décide de tout (ADR-003) ; l'horloge du serveur fait foi. Limiter `/api/scan/` au
niveau du reverse proxy.
