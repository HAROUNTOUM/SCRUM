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

## Accessibilité et responsive
- Contraste WCAG AA, navigation clavier complète, libellés explicites, focus visible.
- Écrans prioritaires : connexion `@estin.dz`, tableau de bord administrateur, séance /
  lecteur virtuel, espace étudiant / justification.
