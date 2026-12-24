# Charte d'API — Registre M1

Statut : validée au Sprint 1 ; opérationnelle au Sprint 2.

## Format et conventions
- Corps de requête et réponse en JSON UTF-8 (`application/json; charset=utf-8`).
- Dates et horodatages au format ISO 8601 avec fuseau explicite ; les dates/heures suivent le
  fuseau de l'établissement (`Africa/Algiers`).
- Ressources au pluriel en `kebab-case` sous `/api/` ; les collections sont paginées par curseur
  (`next`, `previous`, `results`) et non par numéro de page.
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
Toutes les erreurs d'API utilisent la même structure. `details` est une liste vide lorsqu'aucun
détail de champ n'est utile.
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
Content-Type: application/json; charset=utf-8
{"uid": "04A1B2C3"}
```
- Le corps est un objet JSON UTF-8 contenant un UID texte non vide de 64 caractères au maximum.
  Les corps formulaire, JSON invalide ou encodé autrement qu'en UTF-8 sont refusés ; la taille
  maximale du corps est de 2 048 octets.
- `200` succès : `{"ok": true, "code": "...", "message": "...", "late": false}`. Codes métier
  actuels : `opened`, `already_open`, `present`.
- `400` requête invalide ; `401` jeton absent/invalide ; `413` corps trop volumineux ; `422`
  refus métier. Les erreurs utilisent l'enveloppe unique ci-dessus. Exemples de codes métier :
  `unknown_card`, `inactive_card`, `not_allowed`, `no_session`, `session_cancelled`,
  `session_not_open`, `wrong_group`, `duplicate`.
- Seules les requêtes `POST` sont acceptées (`405` pour toute autre méthode, avec la même
  enveloppe d'erreur).

Le serveur décide de tout (ADR-003) ; l'horloge du serveur fait foi. Limiter `/api/scan/` au
niveau du reverse proxy.
