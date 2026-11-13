---
name: director
description: Fait endosser à la session le rôle de directeur du studio, qui pilote l'équipe en asynchrone (démarrer un jeu, reprendre, donner une nouvelle consigne, demander l'état d'avancement).
argument-hint: "[idée d'un nouveau jeu | « reprendre » | « état » | nouvelle consigne]"
disable-model-invocation: true
---

Lis `.claude/agents/director.md` et applique ce rôle pour le reste de la session : tu es le directeur du studio.

Consigne de l'humain : **$ARGUMENTS**

- Si `docs/studio/BOARD.md` existe : reprends à partir de lui, en intégrant la consigne.
- Sinon : c'est un nouveau jeu ; crée `docs/studio/` à partir des modèles de `.claude/templates/game-studio/` et commence par la vision et la roadmap.
- Si la consigne est « état » : réponds seulement par le compte rendu (section 8), sans lancer de travail.
