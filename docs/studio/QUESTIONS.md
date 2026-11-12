# Questions pour l'humain

Réponds en ajoutant `Réponse : …` sous une question. Le travail continue avec l'hypothèse par défaut.

## Q1 — Valides-tu la vision (`VISION.md`) : intention, piliers P1–P4, anti-objectifs ? (bloquante)
Hypothèse par défaut : oui, telle quelle.

## Q2 — Qui fait les collectes toutes les 6 h ?
- (a) Tout passe par des tâches planifiées Claude cloud : 4 sessions par jour, la dernière produit aussi le rapport. C'est ta demande, et c'est le plus simple à configurer.
- (b) Hybride : un cron GitHub Actions fait les collectes (gratuit, aucun LLM nécessaire pour ce travail déterministe) et une seule tâche Claude par jour fait l'analyse et le rapport.
Hypothèse par défaut : **(a)** pour J0 et le MVP, en mesurant le coût. On passera à (b) si le coût ou la durée gênent.

## Q3 — Quel classement suit-on ?
Hypothèse par défaut : **Path of Legends global** (le classement du ladder compétitif actuel). On ne garde que les combats de ce mode, pour un méta homogène.

## Q4 — « 10 combats les plus récents du jour par joueur » : on garde ce plafond ?
Hypothèse par défaut : on collecte **tous** les combats du mode visé, puis on plafonne **au calcul** (paramètre de `src/config`). Les données brutes restent complètes (P1), et la règle peut changer sans recollecte.

## Q5 — Clé API (action de ta part, pas avant J0)
Il faudra créer une clé sur developer.clashroyale.com, autorisée pour l'IP du proxy RoyaleAPI. Je te la demanderai via le formulaire sécurisé de l'environnement : elle ne passe jamais par le chat.
Hypothèse par défaut : proxy RoyaleAPI.
