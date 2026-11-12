# Tableau de bord du studio

- **Projet :** Clash Royale Meta Tracker — détecter tôt les cartes et les decks qui montent, à partir du Top 1000
- **Jalon en cours :** J0 — Faisabilité (voir `ROADMAP.md`)
- **Phase :** design (vision amendée D5 ; validation finale Q1 en hypothèse)
- **Version de la spec (`docs/GDD.md`) :** — (pas encore rédigée)
- **Écarts spec non tranchés :** 0
- **Lancer :** — (pas encore de code)
- **Dernière mise à jour :** 2026-11-12

## Lots
| Lot | Contenu | Agent | Statut | Résultat / preuve |
|-----|---------|-------|--------|-------------------|
| L1 | Vision, roadmap, orientation technique | director | fait (proposition) | `VISION.md`, `ROADMAP.md`, D1–D4 |
| L2 | Spec J0 + MVP : définition d'un combat, clé de dédup, champs normalisés, métriques de qualité | game-designer | en cours | |
| L3 | Architecture détaillée, `docs/TASKS.md`, squelette `tracker/` | game-architect | à faire (après L2) | |
| L4 | Accès API depuis GitHub Actions (clé, proxy RoyaleAPI, secret `CR_API_TOKEN`) | humain (guidé par director) | à faire | |
| L5 | Script + workflow de faisabilité (`workflow_dispatch`), mesures | gameplay-developer | à faire (après L3, L4) | |
| L6 | Rapport de faisabilité | qa-tester | à faire (après L5) | `docs/qa/FAISABILITE.md` |
| L7 | Projet Supabase + schéma (MVP) | humain + game-architect | à faire (après L6) | |
| L8 | Tâche planifiée Claude du rapport quotidien | director | à faire (v0.2) | |

## En attente de l'humain
Voir `QUESTIONS.md` : Q1 (vision amendée), Q3–Q8 avec hypothèses par défaut. Actions humaines à venir : clé API (Q5), comptes Supabase (Q8).
