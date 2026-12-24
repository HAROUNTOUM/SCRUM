# Modèle de données commun — Module M1

Statut : stabilisé au Sprint 1, implémenté dans les applications Django du dépôt.

## Entités principales
| Application | Modèles | Rôle |
|---|---|---|
| `accounts` | `User`, `Card` | Comptes institutionnels, rôles, cartes RFID actives |
| `academics` | `Promo`, `Section`, `Group`, `Subject`, `Room`, `Reader`, `Slot`, `Session` | Données pédagogiques, lecteurs, emploi du temps, séances |
| `attendance` | `Attendance`, `Scan`, `AlertSent` | Présences/absences, journal des scans, déduplication des alertes |
| `justifications` | `Justification` | Dépôt et traitement des pièces justificatives |
| `core` | `Setting`, `Notification`, `AuditLog`, `SiteConfig` | Paramètres, notifications in-app, audit, identité |

## Invariants métier
1. **Unicité de carte** : une seule carte active par personne (`Card`).
2. **Unicité de pointage** : une carte ne peut pointer qu'une seule fois par séance (`Scan`).
3. **Appartenance** : un étudiant appartient à un groupe ; un pointage hors groupe est refusé.
4. **Intégrité des séances** : une séance annulée ou non tenue ne compte ni comme réalisée ni
   dans les absences ; seules les séances clôturées génèrent le volume horaire effectué.
5. **Immutabilité de l'audit** : `AuditLog` est en ajout seul (ADR-006).
6. **Conservation des personnes** : les utilisateurs sont désactivés, jamais supprimés.
7. **Seuil d'alerte** : `AlertSent` garantit une seule alerte par franchissement (ADR-005).

## Délais et seuils par défaut (paramétrables dans *Paramètres*)
- Seuil d'absences : 3 par matière, absences justifiées comprises.
- Tolérance d'ouverture de séance : 15 min avant le début du créneau.
- Seuil de retard : 15 min après le début.
- Délai de justification : 7 jours depuis la date de l'absence.
- Pièce jointe : PDF, JPG ou PNG, taille maximale 5 Mo.
