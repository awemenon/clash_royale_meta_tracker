# Vision — Clash Royale Meta Tracker

> Propriétaire : **director**. Toute modification demande l'accord de l'humain.
> Statut : **PROPOSITION — en attente de validation** (Q1 dans `QUESTIONS.md`)
> Document source : `docs/source/architecture_initiale.md`

## Intention
Repérer **avant tout le monde** les cartes et les decks qui montent dans le méta de Clash Royale, à partir des combats des meilleurs joueurs. On les observe chaque jour via l'API officielle.
Les chiffres sont calculés par du code. Claude les **interprète** et rédige un rapport quotidien lisible.

## Expérience visée
Chaque matin, un rapport court répond à la question « qu'est-ce qui bouge dans le méta, et pourquoi ? ». Chaque affirmation est accompagnée de son chiffre, de la taille d'échantillon et du segment concerné (Top 100, 500 ou 1000). Tout le système tient dans **un seul repo** et **une tâche planifiée**, sans serveur à maintenir.

## Piliers
| ID | Pilier | Ce que ça implique concrètement |
|----|--------|---------------------------------|
| P1 | **Données fiables d'abord** | Historique sans trou, combats dédupliqués, mesure de la qualité de collecte (couverture, doublons, erreurs API) à chaque passage. Aucune statistique sans cette base. |
| P2 | **Chiffres par le code, sens par Claude** | Toute statistique est produite par des scripts Python déterministes et reproductibles depuis les données brutes. Claude ne lit que le snapshot agrégé et n'invente aucun chiffre. |
| P3 | **Signal tôt, pas bruit** | On privilégie les signaux précoces (Top 100 en avance sur le Top 1000, accélération). Chaque signal porte un intervalle ou un échantillon minimal. Un signal sous le seuil de confiance n'est pas publié. |
| P4 | **Zéro infrastructure** | Pas de serveur, de base de données hébergée ni de frontend à déployer au départ. Repo git + tâche planifiée Claude cloud + fichiers de données. |

## Anti-objectifs (ce que l'outil n'est pas)
- Pas de PostgreSQL, FastAPI, Redis, Celery, Next.js ni Docker tant que les fichiers + DuckDB/pandas suffisent. Kubernetes est exclu.
- Pas d'outil temps réel : la granularité est le jour, avec plusieurs collectes par jour.
- Pas de LLM pour compter, moyenner ou classer. Pas d'envoi de battlelogs bruts à Claude.
- Pas de suivi de joueurs individuels pour eux-mêmes : les joueurs sont un échantillon, pas un sujet.
- Pas de prédiction avant d'avoir plusieurs semaines d'historique propre.

## Public et plateforme
- **Public :** l'humain du projet (joueur ou analyste), puis éventuellement une communauté (Discord).
- **Plateforme :** repo GitHub `clash_royale_meta_tracker`, sessions Claude Code cloud déclenchées par tâche planifiée, rapports en Markdown dans le repo.
- **Rythme :** collecte toutes les 6 h et un rapport par jour.
