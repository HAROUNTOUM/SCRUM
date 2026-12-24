# Carte fonctionnelle — Module M1

Statut : proposition à valider en revue de sprint. La validation de la matrice doit être consignée par l'équipe métier.

## Domaines fonctionnels

| Domaine | Fonctions couvertes |
|---|---|
| Authentification et comptes | Connexion institutionnelle, gestion des comptes et attribution des rôles |
| Données pédagogiques | Gestion des promotions, sections, groupes, matières, emplois du temps, salles, personnes, cartes et lecteurs RFID |
| Pointage RFID | Ouverture et clôture des séances, lecture des badges étudiants et simulation de lecteur |
| Assiduité et justifications | Enregistrement des présences, retards et absences, alertes de seuil, dépôt et traitement des justificatifs |
| Pilotage et rapports | Tableau de bord, suivi du volume horaire, exports et paramètres de l'établissement |

## Matrice acteurs / domaines

| Acteur | Authentification et comptes | Données pédagogiques | Pointage RFID | Assiduité et justifications | Pilotage et rapports |
|---|---|---|---|---|---|
| Étudiant | Se connecter | — | Badger pour enregistrer sa présence | Consulter ses absences, déposer une justification et suivre son statut | — |
| Enseignant | Se connecter | Consulter les données de ses séances | Ouvrir et clôturer sa séance, consulter la liste du jour | — | — |
| Administrateur | Gérer les comptes et les rôles | Gérer les données pédagogiques, cartes et lecteurs | Superviser le dispositif de pointage | Consulter les absences et traiter les justificatifs | Consulter les indicateurs, suivre le volume horaire, exporter les rapports et gérer les paramètres |
| Lecteur RFID | — | — | Transmettre l'UID de la carte au serveur | — | — |
| Système | — | — | Clôturer les séances arrivées à échéance | Générer les absences et envoyer les alertes de seuil | Calculer les indicateurs et rapports |

## Validation en revue de sprint

La revue doit confirmer la couverture des cinq domaines, les droits associés à chaque acteur et les actions automatisées attribuées au système. Consigner la décision et les éventuels ajustements dans le compte rendu de revue.
