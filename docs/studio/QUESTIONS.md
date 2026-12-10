# Questions pour l'humain

Réponds en ajoutant `Réponse : …` sous une question. Le travail continue avec l'hypothèse par défaut.

## Q1 — Valides-tu la vision (`VISION.md`) : intention, piliers P1–P4, anti-objectifs ? (bloquante)
Hypothèse par défaut : oui, telle quelle.
Réponse : vision validée telle quelle (2026-11-15). → D69

## Q2 — Qui fait les collectes toutes les 6 h ?
- (a) Tout passe par des tâches planifiées Claude cloud : 4 sessions par jour, la dernière produit aussi le rapport. C'est ta demande, et c'est le plus simple à configurer.
- (b) Hybride : un cron GitHub Actions fait les collectes (gratuit, aucun LLM nécessaire pour ce travail déterministe) et une seule tâche Claude par jour fait l'analyse et le rapport.
Réponse : (b) hybride avec GitHub Actions, plus Supabase et Vercel (2026-11-12). → D5

## Q3 — Quel classement suit-on ?
Hypothèse par défaut : **Path of Legends global** (le classement du ladder compétitif actuel). On ne garde que les combats de ce mode, pour un méta homogène.
Réponse : Path of Legends seulement (2026-11-15). → D69

## Q4 — « 10 combats les plus récents du jour par joueur » : on garde ce plafond ?
Hypothèse par défaut : on collecte **tous** les combats du mode visé, puis on plafonne **au calcul** (paramètre de `src/config`). Les données brutes restent complètes (P1), et la règle peut changer sans recollecte.
Réponse : on collecte tout ; le plafond s'applique au calcul (2026-11-15). → D69

## Q5 — Clé API (action de ta part, pas avant J0)
Il faudra créer une clé sur developer.clashroyale.com, autorisée pour l'IP du proxy RoyaleAPI, puis l'ajouter toi-même comme secret GitHub `CR_API_TOKEN` (Settings → Secrets and variables → Actions). Ne la colle jamais dans le chat.
Hypothèse par défaut : proxy RoyaleAPI.
Réponse : clé créée pour l'IP du proxy RoyaleAPI et ajoutée en secret GitHub `CR_API_TOKEN` (2026-11-14).

## Q6 — Supabase : offre gratuite (500 Mo) ou Pro (25 $/mois, 8 Go) ?
Avec le schéma compact (D6), la spec v1 estime ~3,2 Mo/jour, soit ~110 jours avant 70 % du quota (D8). **Devient bloquante avant le MVP si J0 mesure moins de 90 jours.** Il faudra ensuite purger les combats de plus de N jours (en gardant les agrégats) ou passer en Pro.
Hypothèse par défaut : **gratuit**, alerte à 70 % du quota, et rétention des combats bruts en base décidée à l'approche du seuil.
Réponse : gratuit, quitte à ne garder qu'une période limitée de données (2026-11-13). → D31

## Q7 — Le repo est-il public ou privé ?
Cela change le quota de minutes GitHub Actions (illimité ou 2 000 min/mois) et la visibilité des snapshots et des rapports.
Hypothèse par défaut : **privé**, avec mesure des minutes consommées en J0.
Réponse : privé (2026-11-14). Budget `ACTIONS_MINUTES_MONTHLY_BUDGET = 2000` confirmé.

## Q8 — Création des comptes (action de ta part, pas avant le MVP)
Projet Supabase (région UE), puis l'URL du pooler en mode session dans le secret GitHub `SUPABASE_DB_URL` (D16).
Réponse : projet créé (2026-11-13). Secret `SUPABASE_DB_URL` créé (2026-11-13). Migration appliquée dans le SQL Editor par l'humain (2026-11-13) : 5 tables créées. Vercel en v0.4 seulement.

## Q9 — Fusion sur `main` avant J0 (action ou accord de ta part)
Les cron GitHub ne tournent que sur la branche par défaut. Pour lancer la sonde J0, il faudra fusionner la branche de travail dans `main` (par une PR), puis créer la variable de dépôt `PROBE_ENABLED = true`.
Hypothèse par défaut : je te propose la PR quand la sonde sera prête (après T9). Rien n'est fusionné sans ton accord.
Réponse : fusion autorisée par l'humain (2026-11-13). PR #1 fusionnée sur `main` (commit `ed1bdf6`), CI verte. `PROBE_ENABLED` reste à créer après le premier passage manuel (T10).

## Q10 — Archivage des saisons : que garder d'une saison terminée ?
Idée de l'humain (D44) : un archivage très minimaliste des résultats d'une saison, une fois les combats bruts purgés (60 jours).
Hypothèse par défaut : à la fin de chaque saison, un fichier JSON compact par saison (usage et winrate par carte et par deck du Top 1000, segments Top 100/500/1000), versionné dans le dépôt. À cadrer avec v0.2 (rapport quotidien), pas avant.
Réponse : garder les combats le temps d'une saison, puis archiver l'essentiel à la fin de chaque saison, dans un jalon dédié plus tard (2026-11-14). → D46, jalon v0.2.1

## Q11 — Nom et adresse du site public
Le site v1 est public (D53). Il lui faut un nom affiché et une adresse. La politique de contenu de fans de Supercell autorise l'usage non commercial et non officiel ; un nom qui ne laisse pas croire à un site officiel est plus sûr.
Hypothèse par défaut : nom « CR Meta Tracker », adresse gratuite `cr-meta-tracker.vercel.app` (sous-domaine Vercel), sans nom de domaine acheté.
Réponse : proposition validée : « CR Meta Tracker », `cr-meta-tracker.vercel.app` (2026-11-14). → D58

## Q12 — Revue J0 : cadence et empreinte en base (bloque la spec v2.6 et la mise en service)
Le rapport `docs/qa/FAISABILITE.md` conclut « go MVP » sous deux conditions. À 3 h, 4,5 % de combats manqués (seuil 3 %) ; à 2 h, 0,26 %. Pic de la base à 70,7 % du quota en l'état ; 58,4 % avec une grâce de purge de 3 j et des classements gardés 7 j.
Hypothèse par défaut : **2 h, grâce 3 j, classements 7 j** (recommandation du rapport). Elle n'est pas appliquée tant que tu n'as pas répondu : l'humain a choisi de décider plus tard (2026-11-15).
Réponse : go pour la mise en production, 2 h entre les collectes et grâce de 3 jours (2026-11-15). → D62. Les classements gardés 7 jours ne sont pas mentionnés : voir Q14.

## Q13 — Fusion sur `main` après J0
Réponse : oui, par une PR quand c'est prêt (2026-11-15). → D60

## Q14 — [fermée : non, D155] — Garder les classements (`player_rankings`) seulement 7 jours ?
Avec 2 h et une grâce de 3 j (D62), le pic estimé est de 322 Mo, 64,3 % du quota : sous l'alerte de 70 %, au-dessus de la cible de 60 %. Ne garder que 7 jours de classements le ramènerait à 292 Mo, 58,4 %.
Hypothèse par défaut : **non pour l'instant**. On mesure la taille réelle pendant les premiers jours du MVP et on décide avant le premier pic (purge de la saison de novembre le 2026-12-10).

## Q31 — Faut-il aussi un thème clair pour le site ?
Le design system L60 ne prévoit qu'un thème sombre bleu nuit (D75).
Hypothèse par défaut : **non pour le v1** ; un thème clair (via `prefers-color-scheme`) pourra être ajouté plus tard sans toucher aux composants, puisque tout passe par les tokens.
Réponse : oui, un thème clair aussi, avec la possibilité de basculer (2026-11-17). → D77

## Q32 — Texte distinct quand les signaux ne sont pas encore calculables ?
Au lancement (et en début de saison), les signaux de 3 j demandent 6 jours valides et ceux de 7 j en demandent 14. Avant, S1 affiche « Aucun signal au-dessus des seuils aujourd'hui », ce qui laisse croire que rien ne bouge alors que rien n'est encore mesurable. C'est le cas le 19/11.
Hypothèse par défaut : **oui**, un texte exact distinct (« pas encore assez de jours pour calculer des signaux : premiers signaux attendus le … »), spécifié puis codé **juste après l'ouverture** (D90). À avancer avant l'ouverture si vous le souhaitez.
Réponse : d'accord avec l'hypothèse (2026-11-18). → D93

## Q33 — Afficher un résumé de la qualité de collecte (couverture, doublons, erreurs) ?
Hypothèse par défaut : **reporté à v0.4** ; le site garde « jour valide / incomplet » et ses raisons.
Réponse : d'accord avec l'hypothèse (2026-11-18). → D93

## Q34 — Afficher l'heure de mise à jour quotidienne (03:50 UTC) ?
Hypothèse par défaut : **oui**, lue dans le snapshot, à intégrer dans la revue du parcours (L76) puis codée après l'ouverture.
Réponse : d'accord avec l'hypothèse (2026-11-18). → D93

## Q35 — R4 : regrouper les signaux de l'accueil par carte ?
Aujourd'hui l'accueil liste chaque signal séparément (une même carte peut apparaître 3 fois : segments, fenêtres). Proposition : une carte de signal par (carte, type), une ligne par segment ; au bureau, RISING / FALLING / ANOMALY côte à côte. À 360 px, lire ce qui bouge passe de 3,5 à 2,6 écrans ; au bureau, les trois types tiennent dans le premier écran. Maquettes : `docs/design/captures/l76-s1-accueil--{mobile,bureau}.png` (avant : `reel-v1-3--s1--360.png`).
Hypothèse par défaut : **oui**, après l'ouverture.
Réponse : absorbée par la refonte de l'accueil (D95, Q37).

## Q36 — R6 : ajouter une recherche de carte ?
Aujourd'hui, trouver une carte demande de trier le tableau de ~125 cartes (≈ 8 écrans à faire défiler sur mobile). Proposition : un champ « Chercher une carte » sur l'accueil (fonctionne sans JavaScript, mène à `/cartes?q=…`) et un filtre par nom sur la page Cartes. Coût : sur mobile, les signaux de l'accueil descendent d'environ 190 px (≈ 60 px si le champ n'est que sur la page Cartes). Maquettes : `docs/design/captures/l76-s2-cartes--{mobile,bureau}.png`.
Hypothèse par défaut : **oui, sur les deux pages**, après l'ouverture.
Réponse : intégrée à la variante C (encadré « Explorer les cartes ») et à S2 (D96).

## Q37 — Quelle variante pour le nouvel accueil ?
Captures : `docs/design/captures/l77-s1-{a,b,c}--{mobile,bureau}.png` (thème clair : suffixe `-clair`), jour d'ouverture : `l77-s1-c-ouverture--*.png`.
- **A, compacte** : structure actuelle, une ligne par signal ; 197 nombres, 5,0 écrans sur mobile.
- **B, résumé du jour** : 3 blocs (monte / chute / rupture), 5 cartes max chacun, n et delta visibles ; le tableau des cartes les plus jouées part sur la page Cartes ; 76 nombres, 2,7 écrans.
- **C, épurée** : une phrase-titre calculée par règles fixes (« ▲ 4 cartes montent, ▼ 1 carte chute… »), une ligne par carte, chiffres dépliables sur place ; 44 nombres, 2,0 écrans sur mobile, 1 écran au bureau.
Hypothèse par défaut : **C** (recommandation du ui-designer et du director), B en repli.
Réponse : C (2026-11-18). → D96

## Q38 — Schéma du snapshot : `card_snapshot/2` ou clé optionnelle dans `/1` ?
Réponse (director, D98) : `card_snapshot/2` ; le site continue de lire les snapshots `/1` (historique) et revient au comportement v2.10 si les nouvelles clés manquent. Forme exacte : game-architect, dans L79.

## Q39 — La recherche ne parcourt que les cartes de la vue en cours
Réponse (director, D98) : accepté pour la v1 (hypothèse du designer).

## Q51 — Navigation quand les archétypes arriveront (v0.3b) ?
Canevas, artboard « En-tête — entrée Archétypes ». A : ajouter « Archétypes » (5 entrées ; sur téléphone l'en-tête passe probablement sur 2 lignes). B : « Archétypes » remplace « Mentions » dans l'en-tête (Mentions reste dans le pied de page de chaque page). C : navigation inchangée, accès par la page Cartes (2 actions).
Hypothèse par défaut : **B** (recommandation du ui-designer), décision à prendre au cadrage de v0.3b.
Réponse : il faut d'autres entrées, sinon les pages deviennent lourdes (2026-11-18). → D105

## Q52 — Le z des signaux (M39/M40) sur Σw ou sur n_eff ?
Hypothèse par défaut (director, D109) : **Σw**, plus prudent (n_eff peut être ≈ 1,8 fois plus grand et ferait sortir plus de signaux).

## Q53 — Intervalles trop étroits avec la pondération ?
Avec des poids < 1 pour les gros joueurs, la taille effective de Kish n_eff = (Σw)²/Σw² est **plus grande** que Σw (jusqu'à ≈ 3,4 fois), donc les intervalles deviennent plus étroits qu'avec le plafond, alors que les parties d'un même joueur ne sont pas indépendantes (même deck). Options : (a) Kish tel que décidé (intervalles plus étroits) ; (b) borner n_eff à Σw (intervalles comme aujourd'hui, prudent) ; (c) variance par grappes de joueurs (plus juste, plus coûteux, v0.2+).
Hypothèse par défaut (director) : **(b)** pour la v1, Σw² gardé pour mesurer l'écart ; (c) à étudier à la revue v0.2.
Réponse : (b) (2026-11-19). → D111

## Q54 — Pages de saison passée calculées avec une autre méthode que la saison en cours
Réponse (director, D115) : option (b) — la série d'une saison passée est tracée avec sa propre méthode, accompagnée d'une phrase qui la nomme ; H2 ne vaut que pour la saison en cours.

## Q55 — Archivage de saison (v0.2.1) : quoi garder, où, et quand purger ?
Contexte (2026-12-05) : la purge automatique des combats de novembre est prévue le **jeudi 2026-12-10 à 08:17 UTC** (D47, D62). Survivent aujourd'hui : l'archive brute (release `archive-2026-11`, 164 passages, 177 Mo), les agrégats `card_daily_*` (jamais purgés), les snapshots quotidiens dans git (~1,6 Mo/jour). Disparaissent : `battles` et `player_rankings`, donc tout ce qui touche aux **decks** (archétypes, win conditions, paires) au-delà du snapshot.
Proposition du director : un **bilan de saison** compact (`data/seasons/AAAA-MM.json`, < 1 Mo, + table `season_summary`), calculé par le code (P2), contenant : (1) cartes × segment (usage, winrate Wilson, n, rangs début/fin/pic, tendance, part évolution/héros) ; (2) decks et archétypes (top decks ≥ seuil, pivots, familles de win conditions, paires fréquentes) ; (3) méta global (combats, joueurs, decks distincts, diversité, élixir moyen, ref_wr) ; (4) qualité et comparabilité (jours valides, méthode, `config_hash`, `git_sha`) ; (5) écarts avec la saison précédente. Garde : une saison sans bilan validé n'est pas purgée.
Questions : (a) l'archive brute en releases est-elle gardée indéfiniment (filet pour recalculer) ? (b) novembre : laisser la purge du 10/12 et refaire le bilan depuis l'archive brute, ou différer la purge ? (c) faut-il ranger les snapshots quotidiens d'une saison close (git) dans le bilan ou dans une release ?
Hypothèse par défaut : (a) oui, gardée ; (b) on laisse la purge du 10/12 (l'archive brute permet le rejeu, vérifié en L84) et le bilan de novembre est produit depuis l'archive ; (c) les snapshots d'une saison close partent dans la release de la saison, git ne garde que le bilan.
Réponse : options par défaut validées par l'humain (2026-12-05) : (a) archive brute gardée indéfiniment ; (b) purge de novembre maintenue au 10/12, bilan de novembre calculé depuis l'archive brute ; (c) snapshots d'une saison close déplacés dans la release de la saison. → D139
