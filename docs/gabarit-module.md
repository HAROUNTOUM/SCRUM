# Gabarit de module

Statut : livré au Sprint 2, utilisé pour les premiers développements du Sprint 3.

## Arborescence
```
<module>/
├── models.py          # entités et contraintes d'intégrité
├── services.py        # règles métier (indépendantes de l'HTTP)
├── forms.py           # validation des entrées
├── views.py           # contrôle d'accès par rôle + orchestration
├── urls.py            # routes nommées
├── templates/<module>/
├── migrations/
└── tests/             # tests unitaires (services) et d'intégration (vues)
```

## Règles imposées
1. Toute règle métier réside dans `services.py` et est testée indépendamment de la couche Web.
2. Validation stricte des entrées (formulaire ou schéma) avant toute écriture.
3. Contrôle d'accès par rôle sur chaque vue ; aucune élévation de privilège côté navigateur.
4. Écriture dans `AuditLog` pour tout changement de statut (ADR-006).
5. Couverture de test ≥ 80 % vérifiée par la CI ; migrations sans divergence
   (`makemigrations --check --dry-run`).
6. Respect du design system ESTIN (`docs/design-system.md`) pour les écrans.

## Création d'un module
```bash
python manage.py startapp <module>
# puis appliquer l'arborescence ci-dessus et l'ajouter à INSTALLED_APPS dans config/settings.py
```
