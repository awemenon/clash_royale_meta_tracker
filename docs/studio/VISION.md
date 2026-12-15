# Vision — Clash Royale Meta Tracker

> Propriétaire : **director**. Toute modification demande l'accord de l'humain.
> Statut : **amendée le 2026-11-12 à la demande de l'humain** (P4 et anti-objectifs : Supabase + Vercel + GitHub Actions, D5). **Validée par l'humain le 2026-11-15** (Q1, D69). Anti-objectif « suivi de joueurs » amendé le 2026-12-14 à la demande de l'humain (D153).
> Document source : `docs/source/architecture_initiale.md`

## Intention
Repérer **avant tout le monde** les cartes et les decks qui montent dans le méta de Clash Royale, à partir des combats des meilleurs joueurs. On les observe chaque jour via l'API officielle.
Les chiffres sont calculés par du code. Claude les **interprète** et rédige un rapport quotidien lisible.

## Expérience visée
Chaque matin, un rapport court répond à la question « qu'est-ce qui bouge dans le méta, et pourquoi ? ». Chaque affirmation est accompagnée de son chiffre, de la taille d'échantillon et du segment concerné (Top 100, 500 ou 1000). Tout le système repose sur des **services managés** (GitHub Actions, Supabase, Vercel, tâche planifiée Claude), sans serveur à opérer.

## Piliers
| ID | Pilier | Ce que ça implique concrètement |
|----|--------|---------------------------------|
| P1 | **Données fiables d'abord** | Historique sans trou, combats dédupliqués, mesure de la qualité de collecte (couverture, doublons, erreurs API) à chaque passage. Aucune statistique sans cette base. |
| P2 | **Chiffres par le code, sens par Claude** | Toute statistique est produite par des scripts Python déterministes et reproductibles depuis les données brutes. Claude ne lit que le snapshot agrégé et n'invente aucun chiffre. |
| P3 | **Signal tôt, pas bruit** | On privilégie les signaux précoces (Top 100 en avance sur le Top 1000, accélération). Chaque signal porte un intervalle ou un échantillon minimal. Un signal sous le seuil de confiance n'est pas publié. |
| P4 | **Aucun serveur à opérer** | Uniquement des services managés, en offre gratuite tant que possible : GitHub Actions (collecte), Supabase (Postgres), Vercel (site), tâche planifiée Claude cloud (rapport). Pas de machine, de conteneur ni de backend maison à maintenir. |

## Anti-objectifs (ce que l'outil n'est pas)
- Pas de backend maison (FastAPI), de Redis, de Celery, de Docker ni de Kubernetes. Le site lit Supabase directement, en lecture seule.
- Pas de dépassement silencieux des quotas gratuits : la taille de la base est mesurée à chaque collecte.
- Pas d'outil temps réel : la granularité est le jour, avec plusieurs collectes par jour.
- Pas de LLM pour compter, moyenner ou classer. Pas d'envoi de battlelogs bruts à Claude.
- Pas de suivi de joueurs individuels pour eux-mêmes : pas de fiche, d'historique ni de profil par joueur. **Amendé le 2026-12-14 (D153)** : les vidéos peuvent citer le **pseudo** d'un joueur du Top 1000 pour raconter un fait de jeu (exploit, match serré, montée au classement) ; le site, lui, reste sans donnée de joueur.
- Pas de prédiction avant d'avoir plusieurs semaines d'historique propre.

## Public et plateforme
- **Public :** l'humain du projet (joueur ou analyste) ; site public en lecture seule dès le site v1 (D53), puis éventuellement une communauté (Discord).
- **Plateforme :** repo GitHub `clash_royale_meta_tracker`, GitHub Actions, Supabase, Vercel (site v1 du méta des cartes avancé en parallèle de v0.2, D53 ; site complet en v0.4), tâche planifiée Claude cloud.
- **Rythme :** collecte toutes les 2 h (revue J0, D62) et un rapport par jour.
