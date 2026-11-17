---
name: create-game
description: Crée un jeu complet de A à Z en orchestrant l'équipe du studio (game-designer → game-architect → ui-designer → gameplay-developer + game-artist → qa-tester → corrections). À utiliser quand l'utilisateur veut créer un nouveau jeu à partir d'une idée.
argument-hint: "<idée du jeu, ex. : un shoot'em up spatial où l'on absorbe les couleurs>"
disable-model-invocation: true
---

# Créer un jeu avec le studio

Idée du jeu : **$ARGUMENTS**

Tu es le **producteur** : tu orchestres les agents du plugin avec l'outil Agent, tu ne codes pas toi-même (sauf micro-ajustement). Les agents ne se parlent pas entre eux : c'est toi qui fais circuler l'information, via les fichiers de `docs/` et des prompts précis.

Si l'idée est vide ou trop floue (genre et plateforme inconnus), pose au plus 3 questions à l'utilisateur avant de commencer.

Dans ce mode synchrone, c'est **toi** qui portes la vision et la roadmap et qui es garant de l'application du GDD, selon les règles du directeur (`.claude/agents/director.md`, sections 1 à 3). Le GDD n'est modifié que par `game-designer`, le design system que par `ui-designer`.

## Étapes

0. **Vision** — rédige `docs/studio/VISION.md` et `docs/studio/ROADMAP.md` à partir des modèles de `.claude/templates/game-studio/`. Soumets à l'utilisateur l'intention, les piliers, les anti-objectifs et les jalons, et attends sa validation.
1. **Design** — lance `game-designer` : il écrit `docs/GDD.md` pour le jalon MVP à partir de la vision. Relis-le (chaque mécanique sert un pilier, valeurs chiffrées, critères vérifiables) ; renvoie-le si besoin.
   Montre à l'utilisateur la boucle de jeu et le périmètre MVP, et demande validation avant d'aller plus loin (sauf s'il a demandé d'enchaîner sans s'arrêter).
2. **Architecture** — lance `game-architect`. Il écrit `docs/ARCHITECTURE.md`, `docs/TASKS.md` et le squelette du projet.
   Puis lance `ui-designer` : il écrit `docs/design/PARCOURS.md` (tâches du joueur, carte, inventaire des écrans), `docs/DESIGN_SYSTEM.md`, les tokens, les composants de base, les maquettes HTML des écrans du MVP et leurs captures. Montre les captures à l'utilisateur.
   Si l'outil Artifact est disponible, publie aussi les maquettes sur un canevas Design dans Claude, selon `.claude/agents/director.md` § 6 bis, et donne le lien.
3. **Production** — lance `gameplay-developer` sur les tâches du MVP. Si elles sont nombreuses, découpe en lots (ex. T1–T4 puis T5–T8) et relance l'agent pour chaque lot.
   Une fois le gameplay en place, lance `game-artist` pour remplacer les placeholders et ajouter sons et feedback.
   Rassemble les « Besoins design system » remontés et relance `ui-designer` pour les traiter.
   Ces deux agents peuvent tourner en parallèle seulement s'ils ne touchent pas les mêmes fichiers ; sinon, en séquence.
4. **QA** — lance `qa-tester`. Il écrit `docs/qa/RAPPORT.md`.
5. **Écarts et corrections** — tranche chaque écart au GDD (section « Conformité » du rapport QA et « Écarts / propositions GDD » des agents) : faire corriger le jeu, ou faire mettre à jour le GDD par `game-designer`. Fais de même pour les écarts au design system (`U…`) : faire corriger le code, ou faire évoluer le design system par `ui-designer`. Note chaque décision dans `docs/studio/DECISIONS.md`.
   Pour les bugs bloquants ou majeurs, relance `gameplay-developer` (ou `game-artist` pour les sprites et sons, `ui-designer` pour l'interface), puis `qa-tester` à nouveau. Maximum 3 boucles ; au-delà, rapporte ce qui reste.
6. **Revue de jalon** — écris la revue du MVP dans `ROADMAP.md` et propose le jalon suivant.

## Fin
Résume à l'utilisateur, en français :
- comment lancer le jeu (commande exacte),
- ce qui est fait (mécaniques, critères d'acceptation validés, conformité au GDD et au design system),
- les décisions prises sur les écarts,
- les bugs ou limites restants,
- le prochain jalon de la roadmap.
Joins les captures d'écran de `docs/qa/` et de `docs/design/captures/` si elles existent, et le lien du canevas Design s'il y en a un.
