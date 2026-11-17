---
name: playtest
description: Lance une session de QA/playtest sur le jeu du projet courant et produit un rapport de bugs et d'équilibrage, sans modifier le code.
argument-hint: "[point à tester en priorité]"
disable-model-invocation: true
---

# Playtest

Lance l'agent `qa-tester` sur le jeu du projet courant. Point d'attention éventuel : **$ARGUMENTS**

Ensuite, présente à l'utilisateur :
- jouable oui/non,
- les bugs classés par gravité,
- les écarts au GDD et au design system (sans les trancher : c'est le rôle du directeur),
- les 3 retours d'équilibrage les plus importants,

et propose de lancer `gameplay-developer` pour corriger. Ne corrige rien sans son accord.
