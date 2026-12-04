# Conception : Gestion des absences par cartes RFID (module M1)

Date : 2026-12-03 — Statut : à approuver

## 1. Intention et pourquoi

Automatiser le pointage des enseignants et des étudiants par cartes RFID dans un établissement d'enseignement, pour fiabiliser le suivi de l'assiduité, alerter sur l'absentéisme, faciliter la justification des absences et suivre le volume horaire des enseignants.

Ce document couvre **uniquement le module M1** d'une plateforme plus large (M2 PFE, M3 Parcours pro, non traités ici). Le contexte exact (PFE, commande d'un établissement) n'a pas été précisé : voir « Hypothèses ».

## 2. Objectifs, non-objectifs, anti-objectifs

**Objectifs**
- Pointage par RFID : l'enseignant badge pour ouvrir la séance, les étudiants badgent ensuite.
- Calcul automatique des présents/absents par séance, puis par étudiant et par matière.
- Alerte automatique (étudiant + administration) quand un étudiant atteint le seuil d'absences dans une matière (3 par défaut, paramétrable).
- Espace étudiant : consulter ses absences, soumettre une justification avec document, suivre le statut.
- Espace administrateur : traiter les justificatifs, gérer les données pédagogiques et les cartes, suivre le volume horaire des enseignants, tableau de bord, exports PDF/Excel.
- Traçabilité : historique des changements de statut d'absence.

**Non-objectifs**
- M2 (PFE) et M3 (Parcours pro).
- Sous-modules « futuristes » du schéma : pointage NFC/QR, détection du décrochage, carte étudiante virtuelle.
- Application mobile native. Intégration à un ENT/LMS existant. Gestion de la paie.

**Anti-objectifs (échec même si « ça marche »)**
- Compter comme réalisée une séance annulée ou non confirmée.
- Perdre ou doubler un pointage (carte lue deux fois, rafale de lectures).
- Une absence dont le statut change sans trace de qui l'a changé et quand.

## 3. Contraintes

- Choix de l'utilisateur : **Django + PostgreSQL**, application unique, pages rendues côté serveur.
- Interface en français. Sécurité : mots de passe hachés, CSRF, contrôle d'accès par rôle, jeton d'appareil pour le lecteur, validation des fichiers téléversés (type, taille).
- Le lecteur ne doit pas imposer de logique métier : il envoie un identifiant de carte, le serveur décide.

## 4. Approches envisagées

| Approche | Compromis | Décision |
|---|---|---|
| **A. Django + PostgreSQL monolithe** | Rapide, administration et rôles fournis, déploiement simple ; interface moins « SPA » | **Choisie par l'utilisateur** |
| B. NestJS + React + PostgreSQL | Interface plus riche ; environ deux fois plus de code, administration à refaire | Écartée |
| C. Laravel + MySQL | Équivalent de A côté PHP | Écartée |

Lecteur : le serveur expose un point d'entrée de pointage protégé par jeton d'appareil. Un **simulateur** (page web « badger » + petit script) sert d'abord ; un lecteur USB type clavier ou un ESP32 + RC522 pourra s'y brancher sans changer le serveur. *(Choix de l'assistant, non confirmé par l'utilisateur.)*

## 5. Modèle fonctionnel

**Entités** : Utilisateur (rôle : étudiant, enseignant, admin), Carte RFID (UID, propriétaire, active/désactivée), Groupe, Étudiant (appartient à un groupe), Enseignant, Matière, Salle, Lecteur (jeton, salle), Créneau d'emploi du temps (groupe, matière, enseignant, salle, jour/heure, récurrence), Séance (instance datée d'un créneau : programmée, ouverte, clôturée, annulée), Pointage (carte, lecteur, séance, horodatage, résultat), Présence/Absence (étudiant × séance : présent, absent non justifié, absent justifié), Justification (absence, motif, document, statut : en attente, acceptée, refusée, observation admin), Historique de modification, Paramètre (seuil d'alerte), Notification.

**Déroulé d'une séance**
1. Les séances sont générées à partir de l'emploi du temps.
2. Badge enseignant sur le lecteur d'une salle : le serveur cherche le créneau correspondant (enseignant, salle, heure, avec une tolérance) et ouvre la séance. Incohérence (mauvaise salle/heure, aucun créneau) : refus signalé et enregistré pour l'administration.
3. Badges étudiants : enregistrés pour la séance ouverte. Refusés et signalés : carte inconnue ou désactivée, étudiant hors du groupe, doublon (déjà pointé).
4. Clôture (par l'enseignant, ou automatique à la fin du créneau) : tous les étudiants du groupe sans pointage sont marqués absents.
5. Après clôture, le recalcul des compteurs par étudiant/matière déclenche l'alerte au seuil (une seule fois par franchissement, pas à chaque absence supplémentaire).

**Justification** : l'étudiant dépose motif + document sur une absence ; l'administrateur accepte ou refuse avec observation ; le statut de l'absence passe à « justifiée » si acceptée ; chaque changement est historisé (qui, quand, ancien/nouveau statut).

**Volume horaire** : somme des durées des séances **clôturées** (réalisées) par enseignant, filtrable par enseignant, matière, groupe, période (semaine, mois, semestre) ; comparaison avec les heures prévues ; séances annulées ou jamais ouvertes exclues.

**Tableau de bord administrateur** : totaux (étudiants, enseignants, groupes, matières), séances programmées vs réalisées, taux de présence, étudiants au seuil, absences par statut, justificatifs à traiter, volume horaire, assiduité par groupe et matière. Exports PDF et Excel des listes et rapports principaux.

## 6. Parties décidées par l'utilisateur

- Périmètre : module M1 seul, avec le minimum de socle nécessaire (comptes/rôles, documents, notifications, audit).
- Technologie : Django (+ PostgreSQL).

## 7. Hypothèses de l'assistant (à corriger)

- Notifications d'alerte par **e-mail** et dans l'interface ; pas de SMS.
- Une seule carte active par personne.
- Un étudiant appartient à un seul groupe à la fois.
- Langue unique : français.
- Pas d'import/export de l'emploi du temps depuis un autre logiciel au départ ; saisie via l'administration et import CSV simple.
- Tolérance d'ouverture de séance (ex. 15 min avant/après le début) paramétrable.

## 6 bis. Décision supplémentaire de l'utilisateur

- **Seuil d'alerte** : toutes les absences comptent (justifiées ou non). Une justification acceptée ne fait donc pas baisser le compteur. L'alerte part une seule fois, quand le compteur atteint le seuil dans une matière (seuil global paramétrable, 3 par défaut).

## 7 bis. Décisions de l'assistant après relecture (à corriger)

- **Pointage et retards** : en ligne uniquement ; l'horloge du serveur fait foi. Un badge étudiant avant l'ouverture de séance est refusé (« séance non ouverte ») et enregistré, sans rejeu. Un badge après un seuil de retard paramétrable (15 min par défaut) est compté présent avec un indicateur « retard ». Le doublon signifie : même carte déjà pointée pour la même séance.
- **Lecteurs** : un jeton par lecteur, rattaché à une salle ; l'admin peut le réaffecter. Si deux séances se suivent dans la même salle, la séance retenue est celle dont le créneau contient l'instant du badge.
- **Séances** : générées pour tout le semestre à partir de l'emploi du temps ; une modification de l'emploi du temps n'affecte que les séances futures non ouvertes. Seul l'administrateur annule ou crée une séance de rattrapage ; étudiants et enseignants concernés sont notifiés. Les « heures prévues » comptent les séances non annulées.
- **Enseignants** : une vue minimale (liste du jour, effectif en direct, bouton de clôture). Clôture automatique à la fin du créneau si l'enseignant ne le fait pas.
- **Correction manuelle** : l'administrateur peut corriger une présence (carte oubliée, lecteur en panne) avec un motif obligatoire ; la correction est historisée.
- **Comptes** : saisie manuelle et import CSV (étudiants, groupes, cartes) ; réinitialisation de mot de passe par e-mail ; remplacement de carte = désactivation de l'ancienne et affectation d'une nouvelle.
- **Justificatifs** : délai de dépôt de 7 jours paramétrable ; un refus peut être redéposé une fois ; une justification peut couvrir plusieurs absences ; fichiers PDF/JPG/PNG de 5 Mo maximum.
- **Échelle** : quelques milliers d'étudiants, un seul serveur, SMTP configurable.

## 8. Laissé au constructeur

Découpage en applications Django, schéma de base précis, bibliothèques d'export (ex. openpyxl, reportlab/WeasyPrint), stratégie de tests, mise en page et style de l'interface, format du firmware ESP32 le moment venu, déploiement.
