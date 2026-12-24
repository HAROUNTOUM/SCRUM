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
Toutes les erreurs de l'API, y compris les routes absentes et les erreurs internes, utilisent cette
enveloppe. Les détails et messages ne contiennent ni secret, ni trace d'exception, ni requête SQL.

```json
{
  "error": {
    "code": "validation_error",
    "message": "Requête invalide",
    "details": [{"field": "uid", "message": "UID manquant", "code": "required"}]
  }
}
```

## Contrat du pointage lecteur
```
POST /api/scan/
X-Reader-Token: <jeton du lecteur>
Content-Type: application/json
{"uid": "04A1B2C3"}
```
- `200` `{"ok": true, "code": "...", "message": "...", "late": false}` pour un pointage accepté.
- `422` refus métier dans `error.code` : carte inconnue ou désactivée, hors groupe, doublon,
  séance non ouverte, salle ou horaire incohérent.
- `401` jeton invalide ou absent · `400` corps JSON mal formé.
- `429` limite de 120 scans par minute et par lecteur actif dépassée.

Le serveur décide de tout (ADR-003) ; l'horloge du serveur fait foi. Limiter `/api/scan/` au
niveau du reverse proxy également. Le serveur applique une limite avec le cache Django ; utiliser
un cache partagé (par exemple Redis) lorsque plusieurs processus traitent les requêtes.

## Sécurité du gateway

L'interface web et l'API partagent l'entrée Django, avec les routes API sous `/api/`. Hors
développement, HTTPS est imposé par redirection, avec HSTS. Les réponses incluent une politique CSP
et `X-Frame-Options: DENY`.
