---
name: add-feature
description: Ajoute une fonctionnalité à un jeu existant créé avec le studio — mise à jour du GDD, des tâches, implémentation, assets et QA.
argument-hint: "<fonctionnalité, ex. : ajouter un boss tous les 5 niveaux>"
disable-model-invocation: true
---

# Ajouter une fonctionnalité au jeu

Fonctionnalité demandée : **$ARGUMENTS**

Tu es le producteur ; orchestre les agents du plugin avec l'outil Agent. Tu appliques les règles du directeur (`.claude/agents/director.md`, sections 1 à 3) : le GDD n'est modifié que par `game-designer`, et c'est toi qui tranches les écarts.

1. Vérifie que `docs/GDD.md` existe. Sinon, propose plutôt `/create-game`, ou lance `game-designer` pour rétro-documenter le jeu existant.
2. **Vision et roadmap** — si `docs/studio/VISION.md` existe, vérifie que la fonctionnalité sert un pilier et ne contredit aucun anti-objectif ; sinon, signale-le à l'utilisateur et attends son accord. Place-la dans un jalon de `ROADMAP.md`.
3. `game-designer` : ajoute la fonctionnalité au GDD (nouvelle mécanique `M…`, valeurs chiffrées, critères d'acceptation).
4. `game-architect` : ajoute les tâches correspondantes dans `docs/TASKS.md` (sans refaire l'architecture sauf nécessité).
5. `gameplay-developer` : implémente les nouvelles tâches.
6. `game-artist` : seulement si la fonctionnalité demande de nouveaux visuels ou sons.
7. `qa-tester` : vérifie les nouveaux critères, la conformité au GDD **et** l'absence de régression. Tranche chaque écart (corriger le jeu ou faire mettre à jour le GDD), note-le dans `docs/studio/DECISIONS.md`. Boucle de correction si nécessaire (max 2).

Termine par un résumé court : ce qui a changé, comment le tester, ce qui reste.
