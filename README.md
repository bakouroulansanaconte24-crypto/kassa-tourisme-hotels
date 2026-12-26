# Kassa Tourisme & Hôtels

Socle MVP de démonstration pour la gestion des hôtels, réservations et documents d'accès.

## Déploiement
- Python 3.11+
- `pip install -r requirements.txt`
- Définir `SECRET_KEY`, `DATABASE_URL`, `ALLOW_SETUP`, `ADMIN_USERNAME`, `ADMIN_PASSWORD`.
- Pour initialiser le compte administrateur, activer temporairement `ALLOW_SETUP=true`, ouvrir `/setup`, puis désactiver immédiatement `ALLOW_SETUP`.
- Lancer avec `gunicorn app:app`.

## Limites importantes
Ce dépôt est un prototype MVP, pas une plateforme prête pour une exploitation officielle. Avant toute donnée réelle : ajouter CSRF, limitation des tentatives de connexion, migrations, sauvegardes, validation QR anti-rejeu, journalisation renforcée, politique de confidentialité, tests et configuration HTTPS. Les PDF actuels sont des documents de démonstration. Ne pas saisir de données personnelles réelles avant audit et sécurisation.
