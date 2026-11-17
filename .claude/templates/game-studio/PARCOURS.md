# Parcours joueur et écrans — <Titre du jeu>

> Propriétaire unique : **ui-designer** (UX/UI). Les restructurations sont tranchées par le **director**.
> Répond aux besoins joueur `J…` du GDD. Version : 1 — <date>

## 1. Tâches du joueur
Ce que le joueur vient faire, du plus fréquent au plus rare. Chaque tâche couvre un ou plusieurs besoins `J…`.

| ID | Tâche | Besoins | Fréquence | Étapes (depuis le lancement) |
|----|-------|---------|-----------|------------------------------|
| PA1 | Lancer une partie | J1 | à chaque session | 2 : lancement → menu → partie |
| PA2 | Mettre en pause et reprendre | J… | souvent | |
| PA3 | Rejouer après une défaite | J… | souvent | |
| PA4 | Couper le son | J… | rare | |

## 2. Carte du parcours
```
Lancement → Titre → Menu ─┬─→ Partie (HUD) ─→ Pause ─→ Reprendre / Quitter
                          │         └─→ Fin de partie ─→ Rejouer / Menu
                          └─→ Réglages ─→ Menu
```

## 3. Inventaire des écrans
| Écran | Rôle (une phrase) | Tâches servies | Maquette | Statut |
|-------|-------------------|----------------|----------|--------|
| Menu | point d'entrée de toutes les tâches hors partie | PA1, PA4 | `docs/design/screens/menu.html` | actif |

Statut : `actif`, `proposé`, `à fusionner`, `supprimé` (gardé ici pour l'historique).

## 4. Règles de parcours
- La tâche la plus fréquente (PA1) se fait en 2 étapes au plus depuis le lancement.
- Toute action destructrice (quitter une partie, effacer une sauvegarde) demande confirmation et peut s'annuler.
- On peut toujours revenir en arrière (Échap / bouton retour) sans perdre sa progression.
- <règles propres au jeu>

## 5. Revues de parcours
Une revue par fonctionnalité ou demande qui touche l'interface.

### <Fonctionnalité> — <date>
- **Besoins concernés :** J…
- **Options envisagées :** intégrer à un écran existant / ajouter un écran / restructurer
- **Choix et raison :** <nombre d'étapes avant/après, charge d'information, cohérence>
- **Type de changement :** mineur (décidé par le ui-designer) | restructuration (décision `D…` du director)
- **Effet sur les tâches :** PA… : <n> → <n> étapes

## 6. Journal des modifications
| Version | Date | Changement | Raison | Décision liée |
|---------|------|------------|--------|---------------|
| 1 | <date> | Création | Cadrage | — |
