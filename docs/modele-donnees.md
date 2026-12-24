# Modèle de données commun — Module M1

Statut : stabilisé au Sprint 1, implémenté dans les applications Django du dépôt.

## Entités principales
| Application | Entité | Rôle et liens principaux |
|---|---|---|
| `accounts` | `User` | Compte institutionnel et rôle (`student`, `teacher`, `admin`) ; les profils étudiants sont liés à un groupe par `academics.StudentProfile`. |
| `accounts` | `Card` | UID RFID normalisé, associé à un utilisateur ; une carte désactivée est conservée lors d'un remplacement. |
| `academics` | `Promo`, `Section`, `Group`, `StudentProfile` | Organisation pédagogique : les groupes appartiennent à une promo et éventuellement une section ; un profil étudiant associe un utilisateur à un groupe et à son matricule. |
| `academics` | `Subject`, `Room`, `Reader` | Matières et salles ; chaque lecteur RFID est affecté à une salle. |
| `academics` | `Slot`, `Session` | Créneau hebdomadaire reliant groupe, matière, enseignant et salle ; une séance datée appartient à un créneau et porte son propre statut (programmée, ouverte, réalisée, annulée ou non tenue). |
| `attendance` | `Attendance` | État de présence d'un étudiant pour une séance (présent, absent ou absent justifié), avec indicateur de retard et origine éventuelle manuelle. |
| `attendance` | `Scan` | Événement de badge horodaté, accepté ou refusé, avec son résultat et ses liens éventuels vers carte (UID), lecteur, utilisateur et séance. |
| `attendance` | `AlertSent` | Déduplication de l'alerte d'absentéisme par étudiant et matière. |
| `justifications` | `Justification` | Demande d'un étudiant couvrant une ou plusieurs absences, avec motif, pièce éventuelle, statut et décisionnaire. |
| `core` | `Setting` | Valeur entière paramétrable identifiée par une clé ; les clés métier et valeurs par défaut sont listées ci-dessous. |
| `core` | `Notification`, `AuditLog`, `SiteConfig` | Notification destinée à un utilisateur ; trace d'audit des changements ; identité et configuration générale de l'établissement. |

`Attendance` référence `Session` et `User`. Une justification relie un étudiant à une ou
plusieurs lignes d'absence `Attendance`. Les séances et présences portent l'historique
opérationnel ; les `Scan` conservent les tentatives de pointage, y compris les refus.

## Invariants métier
1. **Carte** : l'UID normalisé est unique. Le remplacement par l'import désactive les autres
   cartes de la personne avant d'activer la nouvelle ; cette règle « une carte active par
   personne » est appliquée par le flux applicatif, pas par une contrainte de base.
2. **Pointage** : une seule présence (`Attendance`) par étudiant et séance ; un nouveau scan
   du même étudiant pour cette séance est refusé. `Scan` est un journal d'événements et peut
   donc contenir plusieurs tentatives pour une même carte et séance.
3. **Appartenance** : un étudiant appartient à un groupe ; un pointage hors groupe est refusé.
4. **Intégrité des séances** : une séance annulée ou non tenue ne compte ni comme réalisée ni
   dans les absences ; seules les séances clôturées génèrent le volume horaire effectué.
5. **Audit immuable** : chaque changement de statut doit être tracé dans `AuditLog` (acteur,
   date, objet, ancien/nouveau statut et motif). Les entrées sont en ajout seul selon ADR-006 ;
   cette règle est applicative, pas une contrainte de base.
6. **Conservation des personnes** : les comptes doivent être désactivés plutôt que supprimés
   afin de conserver l'historique associé (ADR-006) ; cette règle n'est pas garantie par les
   relations de base de données.
7. **Seuil d'alerte** : toutes les absences, justifiées ou non, comptent. `AlertSent` garantit
   une seule alerte par franchissement pour un étudiant et une matière ; elle est réarmée si
   le compteur repasse sous le seuil. Une justification acceptée ne remet pas le compteur à
   zéro (ADR-005).

## Délais et seuils par défaut
Les quatre paramètres entiers ci-dessous sont modifiables dans *Paramètres*. En l'absence
d'une valeur enregistrée, l'application utilise le défaut indiqué.

| Clé (`Setting`) | Défaut | Interprétation |
|---|---:|---|
| `alert_threshold` | 3 absences | Déclenchement de l'alerte par matière ; les absences justifiées sont incluses. |
| `open_tolerance_minutes` | 15 min | Fenêtre de pointage : elle commence ce nombre de minutes avant le début de la séance et se termine à la fin de la séance. |
| `late_minutes` | 15 min | Un pointage est en retard s'il survient après le début de la séance augmenté de ce délai. |
| `justification_days` | 7 jours | Délai de dépôt calculé depuis la date de l'absence ; le dernier jour est inclus. |

La pièce justificative accepte les formats PDF, JPG/JPEG et PNG, jusqu'à 5 Mio. Après un
refus, une absence peut être redéposée une fois. Ces règles de fichier et de redépôt ne sont
pas des paramètres `Setting`.
