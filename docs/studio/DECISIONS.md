# Décisions

| ID | Date | Décision | Raison | Alternative écartée |
|----|------|----------|--------|---------------------|
| D1 | 2026-11-12 | Le studio est utilisé pour un outil data. `docs/GDD.md` = spécification fonctionnelle (métriques M… chiffrées). Le `qa-tester` vérifie les données et les chiffres. Le `game-artist` est hors périmètre jusqu'à v0.4. | Réutiliser la gouvernance vision → spec → code → QA | Créer une autre équipe |
| D2 | 2026-11-12 | Architecture « zéro infra » : tâche planifiée Claude cloud → scripts Python déterministes → fichiers dans le repo (DuckDB) → Claude interprète le snapshot. | P2 et P4 : un seul repo, rien à héberger, l'IA sans clé LLM séparée | Stack PostgreSQL/FastAPI/Redis/Next.js du document source |
| D3 | 2026-11-12 | Le premier jalon est J0 « Faisabilité », avant toute statistique. | Le document source situe lui-même le risque principal dans les données de l'API | Commencer par la collecte complète |
| D4 | 2026-11-12 | La collecte n'appelle jamais l'API par des outils de Claude un à un : un script fait les ~1 000 appels. | Coût, vitesse, reproductibilité | Agent qui interroge l'API par tool calls |
