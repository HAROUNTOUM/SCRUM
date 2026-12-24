# Design system ESTIN — Registre M1

Statut : fixé au Sprint 1, maquettes prioritaires validées au Sprint 2 (14 décembre).

## Palette officielle
| Jeton | Valeur | Usage |
|---|---|---|
| Bleu marine | `#17365D` | Bandeau, en-têtes, navigation, titres |
| Bleu profond | `#102B50` | Fonds sombres, titres de section |
| Cramoisi | `#C62828` | Accents, alertes, actions critiques, filets |
| Papier | `#F3F5F7` / `#E8EDF3` | Fonds clairs, séparateurs |
| Encre | `#0F2138` / `#5B6B80` | Texte principal / secondaire |
| Validé / attente / refusé | `#1B7A4B` / `#96620A` / `#C62828` | Badges de statut |

Identité : logo officiel ESTIN (`static/img/estin-logo.png` et variante clair sur fond sombre),
mode clair et mode sombre documentés.

## Composants de base
- Boutons : primaire, secondaire, danger.
- Cartes KPI, tableaux filtrables et paginés, badges de statut.
- Formulaires avec validation inline, modales de confirmation.
- Centre de notifications et journal du lecteur virtuel.

## Typographie
- Police : Instrument Sans, avec repli sur les polices système sans sérif.
- Texte courant : `--text-base` (environ 15–16 px), interligne 1,55 ; titres et KPI
  utilisent `--text-title` et `--text-kpi`, dimensionnés avec `clamp()`.
- Les nombres de KPI et de tableaux utilisent des chiffres tabulaires ; le mono est
  réservé aux identifiants et valeurs techniques.

## Accessibilité et responsive
- Contraste WCAG AA : au moins 4,5:1 pour le texte courant et 3:1 pour le grand texte
  et les composants d’interface. Les couleurs de texte principales, secondaires,
  d’accent et de statut sont choisies pour respecter ces seuils sur leurs fonds de thème ;
  les contrôles de formulaire ont une bordure dédiée pour rester distincts de leur fond.
- Navigation clavier complète, lien d’évitement vers le contenu, libellés explicites
  et indicateur `:focus-visible` toujours perceptible ; respecter `prefers-reduced-motion`.
- Le thème sombre reprend les mêmes rôles de couleur avec des valeurs adaptées ; le
  choix est mémorisé et, sans choix enregistré, suit la préférence système.
- Écrans prioritaires : connexion `@estin.dz`, tableau de bord administrateur, séance /
  lecteur virtuel, espace étudiant / justification.
