# Conception et réalisation d'une solution intelligente de gestion des absences par cartes RFID

Module SCRUM · Projet M2

Application Django qui automatise le pointage des enseignants et des étudiants par cartes RFID,
calcule les absences par matière, alerte au seuil, gère les justificatifs et le volume horaire des
enseignants. Conception : `docs/superpowers/specs/2026-12-03-gestion-absences-design.md`.
Plan de construction : `docs/superpowers/plans/2026-12-03-gestion-absences.md`.

## Sommaire

- [Gouvernance Scrum et rapports de sprint](#gouvernance-scrum-et-rapports-de-sprint)
- [Démarrage rapide (développement)](#démarrage-rapide-développement)
- [Connexion Google (@estin.dz)](#connexion-google-estindz)
- [Gestion des données](#gestion-des-données)
- [Tests et couverture](#tests-et-couverture)
- [Fonctionnement](#fonctionnement)
- [Tâche périodique (obligatoire en production)](#tâche-périodique-obligatoire-en-production)
- [Lecteur RFID](#lecteur-rfid)
- [Configuration (variables d'environnement)](#configuration-variables-denvironnement)
- [Sécurité et règles de données à connaître](#sécurité-et-règles-de-données-à-connaître)
- [Hors périmètre de cette livraison](#hors-périmètre-de-cette-livraison)

## Gouvernance Scrum et rapports de sprint

**Équipe**

| Rôle | Membre |
|---|---|
| Scrum Master | Djouza Younes |
| Product Owner | Taki Ziani |
| Backend Developer | Toum Abdelalim |
| Frontend Developer & Designer | Youssef Rahal |

**Sprints et rapports** (sources LaTeX + PDF dans `rapports/`, compilation : `make -C rapports`, avec XeLaTeX et le paquet de césure française)

| Sprint | Période | Objectif | Rapport |
|---|---|---|---|
| Sprint 1 | 17 – 30 novembre 2026 | Cadrage : dépôt et accès `@estin.dz`, état des lieux, ADR, charte d'API, modèle de données, design system ; brainstorming, carte fonctionnelle, premières user stories | [`sprint1-cadrage.pdf`](rapports/sprint1-cadrage.pdf) ([`.tex`](rapports/sprint1-cadrage.tex)) |
| Sprint 2 | 1er – 14 décembre 2026 | Socle : authentification, gateway, CI, gabarit de module ; user stories détaillées, maquettes prioritaires, démonstration métier du 14 décembre | [`sprint2-socle.pdf`](rapports/sprint2-socle.pdf) ([`.tex`](rapports/sprint2-socle.tex)) |
| Sprint 3 | 15 – 24 décembre 2026 | Intégration : événements, notifications, génération de PDF, environnement de recette ; premiers développements sur le gabarit, maquettes validées | [`sprint3-integration.pdf`](rapports/sprint3-integration.pdf) ([`.tex`](rapports/sprint3-integration.tex)) |
| Clôture | 28 – 30 décembre 2026 | Revue finale et rétrospective : démonstration transverse, validation des livrables, clôture du backlog | [`revue-finale.pdf`](rapports/revue-finale.pdf) ([`.tex`](rapports/revue-finale.tex)) |

**Documentation d'architecture** : [ADR](docs/adr/),
[charte d'API](docs/charte-api.md), [modèle de données](docs/modele-donnees.md),
[design system](docs/design-system.md), [gabarit de module](docs/gabarit-module.md).

**Organisation GitHub** : 3 jalons (un par sprint), étiquettes `sprint/1..3`,
`axe/architecture`, `axe/metier`, `role/*`, `type/*`, modèles d'issues et de Pull Request,
protection de `main` et pipeline [CI](.github/workflows/ci.yml) (tests, couverture ≥ 80 %,
vérification des migrations et de la configuration de déploiement).

## Démarrage rapide (développement)

Prérequis : Python 3.12 (version utilisée par la CI) et Git. SQLite est utilisé par défaut.

```bash
git clone https://github.com/HAROUNTOUM/SCRUM.git && cd SCRUM
python3 -m venv .venv && . .venv/bin/activate
# Windows (PowerShell) : .venv\Scripts\Activate.ps1, puis $env:DJANGO_DEBUG="1"
pip install -r requirements.txt
export DJANGO_DEBUG=1               # développement uniquement : sans cela, l'application refuse de démarrer
python manage.py migrate
python manage.py seed_demo          # données de démonstration (DEBUG uniquement)
python manage.py runserver
```

Ouvrir http://127.0.0.1:8000/. En développement, la page de connexion propose aussi un formulaire
« Connexion par mot de passe » (désactivé en production) : comptes de démonstration `admin`, `prof1`…`prof3`,
`etu1`…`etu12`, mot de passe `demo-pass-123` (modifiable avec `seed_demo --password`).
**Ne jamais utiliser ces comptes en production.**

### Démonstration en un clic

`DJANGO_DEMO_ACCESS=1` ajoute sur la page de connexion un bouton par rôle (administrateur, enseignant, étudiant)
qui ouvre une session **sans mot de passe** sur des comptes simulés. Au démarrage, le conteneur remplit la base
avec `seed_demo --if-empty` ; une base qui contient déjà des données n'est jamais modifiée.
L'administrateur de démonstration n'est pas super-administrateur et n'a pas accès à `/admin/`.
**À désactiver avant de saisir de vraies données** : n'importe quel visiteur peut entrer.

## Connexion Google (@estin.dz)

Tout le monde se connecte avec Google. Seules les adresses **vérifiées @estin.dz** sont acceptées, et seulement
si un compte avec **la même adresse e-mail** a été créé par l'administration (Données ou import CSV) : la
connexion ne crée jamais de compte. Un compte désactivé est refusé.

1. Google Cloud Console → *API et services* → *Identifiants* → *Créer un ID client OAuth* (type « Application Web »).
2. URI de redirection autorisée : `https://<votre-domaine>/accounts/google/login/callback/`
   (en local : `http://127.0.0.1:8000/accounts/google/login/callback/`).
3. Écran de consentement : type **Interne** si le domaine estin.dz est un Google Workspace (limite d'office
   aux comptes de l'établissement).
4. Variables d'environnement : `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` (et `GOOGLE_ALLOWED_DOMAIN`,
   `estin.dz` par défaut).

Secours : le super-administrateur garde une connexion par mot de passe sur `/admin/` (limitée en tentatives).
Créez-le avec `python manage.py createsuperuser`.

## API mobile

L'application Android utilise `/api/v1/` (contrat dans `docs/charte-api.md`, choix dans `docs/adr/ADR-007.md`).
Elle se connecte avec Google ou, si `DJANGO_DEMO_ACCESS=1`, avec les comptes de démonstration.

## Gestion des données

Menu **Données** : promos → sections (facultatives) → groupes, matières, emploi du temps, étudiants,
enseignants, salles, lecteurs RFID (jeton visible et régénérable), administrateurs (super-administrateur
uniquement). Les personnes ne se suppriment pas : on les désactive, leur historique d'assiduité est conservé.
Un élément encore utilisé (promo avec groupes, créneau avec séances…) ne peut pas être supprimé.

### Import de l'emploi du temps (CSV ou JSON)

*Données → Emploi du temps → Importer*. Périmètre : tout l'établissement, **une promo** ou **une section**
(les lignes hors périmètre sont ignorées et listées). Colonnes / clés JSON :
`promo, section, groupe, jour, debut, fin, matiere, matiere_nom, enseignant, salle`
(`section` et `matiere_nom` facultatives ; `jour` = lundi…dimanche ou 1…7 ; `enseignant` = e-mail d'un
enseignant existant). JSON : une liste d'objets ou `{"creneaux": [...]}`. Modèles téléchargeables sur la page.

- **Tout ou rien** : une ligne invalide ou un conflit (même groupe, enseignant ou salle sur un horaire qui se
  chevauche, dans le fichier ou avec l'existant) et rien n'est enregistré.
- **Simuler seulement** (coché par défaut) montre ce qui serait créé ou supprimé sans rien enregistrer.
- **Remplacer** supprime les créneaux du périmètre absents du fichier, sauf ceux qui ont déjà des séances tenues.
- Réimporter le même fichier ne crée pas de doublon. Générez ensuite les séances (*Séances → Générer*).

Menu **Paramètres** : nom de l'établissement, année universitaire, dates des semestres (utilisées pour le
regroupement « par semestre » et proposées pour générer les séances), envoi des alertes par e-mail, seuil
d'alerte, retard, tolérance d'ouverture, délai de justification.

## Tests et couverture

```bash
python manage.py test
python manage.py test core.tests.test_parcours_transverse   # démonstration transverse de la revue finale
coverage run manage.py test && coverage report
```
La CI (`.github/workflows/ci.yml`) rejette toute PR dont la couverture passe sous 80 %, dont les
migrations sont divergentes ou dont `check --deploy` échoue.

## Fonctionnement

1. L'administrateur crée les groupes, matières, salles, **lecteurs**, enseignants, étudiants et cartes
   (menu *Données*, ou import CSV dans *Outils* : colonnes `matricule, nom, prenom, email, promo, section, groupe, carte` ;
   `section`, `email` et `carte` sont facultatives, l'e-mail doit être en @estin.dz), puis l'emploi du temps
   (créneaux hebdomadaires) et génère les séances sur une période (*Séances → Générer*).
2. L'enseignant badge sur le lecteur de la salle : la séance s'ouvre (tolérance de 15 min avant le début).
3. Les étudiants du groupe badgent : présence enregistrée, « retard » au-delà de 15 min.
4. Clôture par l'enseignant (page *Mes séances*) ou automatique : les non-pointés deviennent absents.
5. À 3 absences (toutes absences comptées, justifiées ou non) dans une matière : alerte à l'étudiant et à
   l'administration, une seule fois.
6. L'étudiant justifie ses absences (délai 7 jours, PDF/JPG/PNG ≤ 5 Mo, une nouvelle tentative après refus) ;
   l'administrateur accepte ou refuse avec observation ; tout est historisé.
7. Volume horaire : « effectuées » = séances **clôturées** ; « prévues » = séances non annulées déjà terminées
   (l'écart ne compte jamais le futur comme manquant) ; les séances à venir sont affichées à part.

Les paramètres se règlent dans le menu *Paramètres*.

## Tâche périodique (obligatoire en production)

Clôture les séances oubliées et marque les séances jamais ouvertes comme « non tenues » :

```bash
python manage.py close_due_sessions     # à lancer toutes les 5 minutes (cron / systemd timer)
```

## Lecteur RFID

Le lecteur envoie seulement l'UID de la carte ; le serveur décide. Chaque lecteur a un **jeton** (visible dans
*Données → Lecteurs*), lié à une salle.

```bash
POST /api/scan/    en-tête X-Reader-Token: <jeton>    corps JSON {"uid": "04A1B2C3"}
200 {"ok": true, "code": "present", ...}     422 refus (carte inconnue, doublon, séance non ouverte…)
401 jeton invalide                            400 requête mal formée
```

- **Simulation** : *Outils → Lecteur virtuel* (même moteur que le vrai lecteur).
- **Lecteur USB « clavier »** ou simulation en terminal :
  `READER_TOKEN=<jeton> python scripts/reader_client.py --url http://serveur:8000`
  (une ligne = un UID). Un ESP32 + RC522 peut envoyer la même requête HTTP.
- Le lecteur doit être en ligne : pas de mise en tampon hors-ligne (l'horloge du serveur fait foi).

## Configuration (variables d'environnement)

| Variable | Rôle |
|---|---|
| `DJANGO_DEBUG` | `1` en développement uniquement ; **`0` par défaut** (sûr) |
| `DJANGO_SECRET_KEY` | obligatoire hors développement (longue chaîne aléatoire) |
| `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_ALLOWED_DOMAIN` | connexion Google (domaine `estin.dz` par défaut) |
| `DJANGO_DEMO_ACCESS` | `1` pour l'accès de démonstration sans mot de passe (désactivé par défaut) |
| `DJANGO_PASSWORD_LOGIN` | `1` pour autoriser la connexion par mot de passe (par défaut : seulement en développement) |
| `DJANGO_BEHIND_PROXY`, `DJANGO_SSL_REDIRECT` | `1` si TLS est terminé par un reverse proxy ; redirection HTTPS (activée par défaut) |
| `DJANGO_ALLOWED_HOSTS` | hôtes autorisés, séparés par des virgules |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | origines HTTPS de confiance |
| `DATABASE_URL` | ex. `postgres://user:pass@host/db` (SQLite par défaut) |
| `DJANGO_EMAIL_BACKEND`, `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, `DEFAULT_FROM_EMAIL` | envoi d'e-mails (console par défaut) |

## Sécurité et règles de données à connaître

- Hors développement : cookies sécurisés, HSTS, redirection HTTPS, e-mail via SMTP (à configurer).
- Connexion limitée à 5 échecs / 15 min par (identifiant, IP) et demandes de réinitialisation limitées par IP
  (cache Django ; utiliser un cache partagé avec plusieurs processus). Limiter aussi `/api/scan/` au niveau du proxy.
- Un créneau d'emploi du temps qui a déjà des séances ouvertes, réalisées, annulées ou non tenues ne peut plus être
  modifié (créer un nouveau créneau) ; la suppression d'un créneau ou groupe ayant un historique est refusée.
  Modifier un créneau n'ayant que des séances programmées supprime celles-ci : relancer « Générer ».
- `/admin/` (administration Django brute) n'est plus qu'un accès de secours pour le super-administrateur ; le travail courant se fait dans *Données*.
- Le jeton d'un lecteur est en lecture seule dans l'administration ; l'action « Régénérer le jeton » le remplace.
- Le délai de justification (7 jours) court depuis la date de l'absence, y compris pour une nouvelle tentative après refus.
- Un lecteur qui détient un jeton valide peut déduire l'état d'une carte (inconnue, désactivée) : protéger les jetons.

## Hors périmètre de cette livraison

Déploiement, lecteur matériel physique (firmware ESP32), modules PFE et Parcours pro, sous-modules
« futuristes » (NFC/QR, décrochage, carte virtuelle). Les documents téléversés sont stockés dans `media/`
(à placer hors du dossier public et à sauvegarder) ; ils sont servis uniquement via une vue authentifiée.
