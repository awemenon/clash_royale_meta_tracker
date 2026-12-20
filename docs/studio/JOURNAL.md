# Journal

| Date heure | Événement |
|------------|-----------|
| 2026-11-12 | Cadrage : document source copié dans `docs/source/`, vision/roadmap proposées, D1–D4. En attente de Q1. |
| 2026-11-12 | Réorientation de l'humain : Supabase + Vercel + GitHub Actions (hybride). Vision amendée (P4), D5–D7, Q6–Q8. |
| 2026-11-12 | Délégation L2 → game-designer (spec J0 + MVP), en arrière-plan. |
| 2026-11-12 | L2 terminé : spec v1 (M1–M26). Relue ; 6 écarts tranchés (D8–D13). |
| 2026-11-12 | Délégation L3 → game-architect (architecture, tâches, squelette), en arrière-plan. |
| 2026-11-13 | L3 terminé : architecture, 21 tâches, squelette, 26 tests verts. Écarts tranchés D14–D18. |
| 2026-11-13 | Délégations en parallèle : L3b → game-designer (spec v1.1) ; L9 → gameplay-developer (T1, T3, T7) ; L10 → gameplay-developer (T8, T13). |
| 2026-11-13 | L3b terminé : spec v1.1. D19–D20. Délégation L11 → game-architect. |
| 2026-11-13 | L9 terminé (T1, T3, T7), tests verts. D21–D22. |
| 2026-11-13 | L10 terminé (T8, T13), tests verts. D23. |
| 2026-11-13 | L11 terminé, 210 tests verts. |
| 2026-11-13 | Délégations en parallèle : L12 → game-designer ; L13, L14, L15 → gameplay-developer (vague 2). |
| 2026-11-13 | L12 terminé : spec v1.2. D24 ; consigne 404/coupe-circuit envoyée au lot L13. |
| 2026-11-13 | L14 terminé (T14), tests verts avec et sans Postgres. D25. |
| 2026-11-13 | L15 terminé (T16), tests verts. D26. |
| 2026-11-13 | Redémarrage du conteneur pendant L13. Travail retrouvé intact sur le disque, vérifié (suite verte, critères T2/T4/D22/D24 présents) et accepté sans rapport. |
| 2026-11-13 | Délégations en parallèle : L16 → game-architect (maintenance) ; L17 → gameplay-developer (T5, T6). |
| 2026-11-13 | L16 terminé (maintenance), tests verts dans les deux modes. |
| 2026-11-13 | Délégation L18 → gameplay-developer (T16b). |
| 2026-11-14 | L17 terminé (T5, T6), tests verts. D27. Pause demandée par l'humain : aucun nouveau lot lancé. |
| 2026-11-14 | L18 terminé (T16b), 404 verts / 436 avec Postgres. Note : une base de test Postgres doit être créée en UTF8. **Studio mis en pause** ; reprise : L19 (correctif TokenBucket), puis T9, puis Q5/Q7/Q9 pour lancer la sonde. |
| 2026-11-14 | Q5 répondue : secret `CR_API_TOKEN` ajouté par l'humain. Studio toujours en pause. |
| 2026-11-14 | Q7 répondue : repo privé. Reprise du studio. Délégations en parallèle : L19 (correctif TokenBucket) et L20 (T9). |
| 2026-11-14 | L19 terminé : correctif TokenBucket (heure du prochain départ), 443 tests verts. |
| 2026-11-13 | Tour du studio publiée (D28), base initialisée avec l'état courant. |
| 2026-11-13 | L20 terminé (T9), 455 tests verts. D29. Délégations L21 (architect) et L22 (T11). Q9 posée à l'humain. |
| 2026-11-13 | L21 terminé : probe.yml prêt pour T10. PR vers main en attente de l'accord de l'humain (Q9). |
| 2026-11-13 | Q9 répondue : PR #1 fusionnée sur main (ed1bdf6), CI verte. D30. Prochaine étape : T10. |
| 2026-11-13 | Q6 : Supabase gratuit avec rétention limitée (D31). Q8 : projet créé ; secret SUPABASE_DB_URL et migration demandés à l'humain. |
| 2026-11-13 | L22 terminé (T11), 479 tests verts. D32. Délégation L25 (performance de normalize_battle) avant T10. |
| 2026-11-13 | L25 terminé : CPU d'un passage divisé par ~2,2. Prêt pour T10 après fusion sur main (accord de l'humain demandé). |
| 2026-11-13 | Feu vert de l'humain : PR #2 fusionnée (63d1268), workflow de sonde lancé à la main sur main (T10). |
| 2026-11-13 | T10, premier passage : échec propre `missing_token` (secret CR_API_TOKEN vide côté workflow). Branche j0-results créée avec le summary. Vérification du secret demandée à l'humain. |
| 2026-11-13 | T10 réussi au 2e essai (secret corrigé par l'humain). D33. Demande à l'humain : variable PROBE_ENABLED=true pour lancer T12. |
| 2026-11-13 | PROBE_ENABLED=true créée par l'humain : début de la sonde horaire de 48 h (T12). Délégation L27 (capacité du battlelog = 30). Page de résultats du premier passage publiée. |
| 2026-11-13 | L27 terminé : BATTLELOG_CAPACITY = 30, 497 tests verts. |
| 2026-11-13 | Q8 terminée : tables Supabase créées par l'humain. |
| 2026-11-13 | Accord de l'humain : étape 6 (MVP) lancée pendant la sonde de 48 h. Délégations parallèles L29 et L30 (contrat d'interface fixé). |
| 2026-11-13 | L29 terminé : finish_job, job_finished_at, deadline de run_fetch. 555 tests verts avec Postgres. |
| 2026-11-13 | L30 terminé (T15), 545 tests verts. D34. Délégation L31 (T17, rejeu). |
| 2026-11-13 | L31 terminé (T17), 564 tests verts. D35. Étape 6 (pipeline MVP) terminée, sauf les ajustements L32 avant mise en service. |
| 2026-11-13 18:36 | T12 bloqué : le cron horaire ne s'est jamais déclenché. Hypothèse : auteur du commit du cron non rattaché à un compte GitHub. Correctif demandé à l'humain. |
| 2026-11-13 19:35 | Toujours aucun run `schedule` au créneau de 19 h 17, malgré le commit de l'humain. Dernière vérification à 20 h 35 ; solution de secours proposée. |
| 2026-11-13 20:20 | Diagnostic du cron (D36). L'humain a désactivé et réactivé les 3 workflows à 20 h 15 UTC. En attente du créneau de 20 h 17. |
| 2026-11-13 20:35 | Toujours aucun run `schedule` après la réactivation des workflows. Test isolé proposé à l'humain (cron-test.yml toutes les 5 min, commité par lui). |
| 2026-11-13 21:36 | Aucun run `schedule` dans le dépôt, y compris Cron-test.yml (toutes les 5 min, commité par l'humain à 21 h 05). Paramètres Actions du dépôt vérifiés, normaux. Restent : facturation du compte, statut GitHub, puis support GitHub. |
| 2026-11-13 22:00 | Facturation vérifiée : 0 $ dû, 0,59 $ sur 12 $ inclus. 5 budgets à 0 $ en état « Usage blocked », aucun moyen de paiement ; budgets non modifiables ni supprimables par l'humain. Hypothèse : ces budgets bloquent la création des passages planifiés. Suite : support GitHub, contournement gratuit au choix de l'humain. |
| 2026-11-13 22:10 | L'humain a rendu le dépôt public (contournement temporaire pour J0). Vérification des crons dans 15 min. |
| 2026-11-13 22:46 | Dépôt public depuis environ 22 h 25 : toujours aucun run `schedule` après 20 min. La visibilité seule ne suffit pas (ou il faut réenregistrer les crons). |
| 2026-11-13 23:26 | Aucun run `schedule` même en public avec Cron-test.yml modifié à 22 h 47. D37 : passage au déclencheur externe proposé à l'humain. |
| 2026-11-14 07:55 | D38 : cron GitHub lacunaire. L'humain a créé un compte cron-job.org, supprimé Cron-test.yml et remis le dépôt en privé. Configuration du déclencheur externe en cours. |
| 2026-11-14 08:15 | cron-job.org configuré par l'humain : test 204, run #5 lancé. Début de la sonde de 48 h (T12). Jeton GitHub à renouveler avant le 2027-02-12. |
| 2026-11-14 08:20 | PROBE_ENABLED=false (cron GitHub de la sonde coupé, cron-job.org seul déclencheur). |
| 2026-11-14 08:40 | Vérification : run #5 (test, 08:15, 2 min 14) et run #6 (cron-job.org, 08:17, 2 min 37) `success`, publiés sur `j0-results`. Déclencheur externe validé. |
| 2026-11-14 09:00 | Analyse préliminaire J0 sur 5 passages (`docs/qa/J0_PRELIMINAIRE.md`) : API go ; décalage de 1 s sur 1,6 % des combats (D39) ; cadence de 6 h probablement insuffisante ; ~5,4 Mo/jour. L32 lancé en parallèle (L32a code, L32b workflows/TASKS). |
| 2026-11-14 09:20 | L32b terminé (d564945) : collect.yml (D34, entrée `trigger`), actions v7, TASKS, ARCHITECTURE §7.1 ; 579 tests verts. D40, D41. Fusion sur main reportée après T12. |
| 2026-11-14 09:40 | L32a terminé (60cd693) : compteurs HTTP et conflits intra-passage dans l'archive, rejeux exclus de M22/M26 ; 579 tests verts, 621 avec Postgres. D42. **L32 terminé.** Suite : L34 (analyse, D41), puis T18 spec v2 et L33 (dédup ±2 s) après le rapport final J0. |
| 2026-11-14 10:00 | L34 terminé (3c9ff6c) : `probe analyze --dispatch-as-schedule-since` (D41), 584 tests verts. |
| 2026-11-14 10:30 | L35 : tour refondue avec le tableau de bord du projet (lots, décisions, roadmap, questions, journal), synchronisé depuis `docs/studio` (D43). BOARD : statuts L5/L6 corrigés, L33 ajouté, section « Prochaines étapes ». |
| 2026-11-14 10:50 | Orientation de l'humain (D44) : cadence 3 h, conservation 60 jours, archivage minimal par saison (Q10). Délégation L36 → game-designer (spec v2, T18). |
| 2026-11-14 11:10 | L36 terminé : spec v2.0 (D26–D44, M27 conservation, §4.7 formules de cadence, §9.3 critères L33). Relue et acceptée. D45. Suite : L37 (architecte : ARCHITECTURE et config à 3 h, clés M27), puis L33 (dev). |
| 2026-11-14 11:30 | D46 (humain) : conservation = une saison (35 j [PROV]), archivage de saison en jalon v0.2.1. Q10 répondue. Consigne envoyée à L37 ; L38 → game-designer (spec v2.1). |
| 2026-11-14 11:50 | L38 terminé : spec v2.1 (35 j, ≈ 220 Mo soit 44 % du quota au préliminaire ; archivage de saison en v0.2.1). Q11 de la spec (saison de 5 semaines) : 35 j gardés ; v0.2.1 calera la purge sur la fin de saison réelle. |
| 2026-11-14 12:00 | D47 (info de l'humain) : saisons du premier lundi du mois ; purge alignée sur les saisons + 7 j de grâce. Consigne envoyée à L37 ; L39 → game-designer (spec v2.2). |
| 2026-11-14 12:10 | L37 terminé (3541785) : config v2 (formules §4.7, D45 (1)), ARCHITECTURE v2 (§3.1 dédup, étape 0, §5.2 purge), T22–T27 dans TASKS ; 594 tests verts. D48. L'architecte reprend pour D47 (saisons). |
| 2026-11-14 12:20 | D49 (humain) : reset de saison à 08:00 UTC ; transmis à L37 et L39. |
| 2026-11-14 12:40 | L37 complété (ef1d678, 4ee358d) : saisons dans config (`season_start`, `season_of`, `season_purge_cutoff`, reset 08:00 UTC), purge par saison dans ARCHITECTURE et T26 ; 599 tests verts. Purge aussi au premier passage après un changement de coupure (transmis à L39). |
| 2026-11-14 13:20 | L39 terminé : spec v2.2 (purge par saison D47/D49, jour valide D45, passages redondants D48). Pic à 42 j : 52 % du quota au préliminaire, 67 % au scénario haut (> cible 60 %, < 70 %) ; leviers listés (Q9 de la spec), à trancher en revue J0. Tour : plaques de nom d'étage sur mobile. |
| 2026-11-14 13:50 | L33 terminé (b38fc0c) : T22 dédup ±2 s, T23 calendrier, T24 étape 0 (arrêt si créneau honoré), T25 `null` au rejeu ; 632 tests verts, 679 avec Postgres. D50. Délégation L40 → gameplay-developer (T27 analyse J0 alignée sur §8 v2, puis T26 purge par saison). |
| 2026-11-14 15:30 | L40 terminé (c37cecf T27, 1d8642b T26) : analyse J0 alignée sur §8 v2.2, purge par saison ; 674 tests verts, 725 avec Postgres. Analyse sur 8 passages : J0-6 go (1 s sur 605 paires fusionnées, 0 conflit), J0-9 go, J0-10 go (pic 42 j ≈ 263 Mo, 53 %), J0-4 no-go douteux. D51. Délégation L41 (enquête J0-4, gel du jour de reset). |
| 2026-11-14 17:00 | L41 terminé (dc10dab, bcdfb05) : cause du J0-4 aberrant trouvée (fenêtre M20 depuis `L`, retours dans le classement, intervalles irréguliers) ; jour du reset figé dans `quality_daily` ; 689 tests verts. Avec la formule proposée : 0 % à 1 h, 0,3 % à 2 h, 3,4 % à 3 h (observés : 5,3 %), sur 3 passages seulement. D52. Délégations L42 (spec v2.3) et L43 (code M20). |
| 2026-11-14 17:30 | L42 terminé : spec v2.3 (M20 `W = max(L, P)`, J0-4 jugé sur l'estimation M20, intervalles réguliers, J0-6, `dt_hist`, gel du jour de reset). Définition de `P` validée et transmise à L43. |
| 2026-11-14 18:00 | L43 terminé (628928a) : M20 selon D52 dans la collecte et l'analyse ; 691 tests verts. Analyse sur 10 passages : J0-4 go sous condition (2 h : 0,26 % ; 3 h : 3,12 %, juste au-dessus de 3 %, sur 4 passages évalués). Décision de cadence à l'analyse finale. |
| 2026-11-14 18:30 | D53 (humain) : site v1 lancé maintenant, méta des cartes, public. Délégations parallèles L44 → game-designer (spec du site v1 et des agrégats de cartes) et L45 → game-architect (architecture du site et du calcul des agrégats). |
| 2026-11-14 18:45 | L'humain a déjà un compte Vercel relié à GitHub, qui voit le dépôt. Import différé jusqu'à ce que le dossier du site existe (Root Directory à fixer par L45). |
| 2026-11-14 19:20 | L44 terminé : spec v2.4, §10 v0.2 (M28–M42 : usage, winrate, segments, fenêtres, Wilson, RISING/FALLING/ANOMALY) et pages du site S1–S5. D54. VISION amendée. Q11 posée (nom et adresse du site). Les cartes J0 n'étant que dans les logs bruts, consigne transmise à L45 (workflow d'agrégats J0). |
| 2026-11-14 20:00 | L45 terminé (1768f42) : option B (Astro statique, JSON commités), workflow `j0-aggregates.yml`, démo sur données réelles (33 955 combats, 123 cartes ; Barbarian Barrel 32 % d'usage le 13/11), tâches T28–T37. D55, D56. Délégations L46 (spec v2.5 : winrate de référence), L47 (T28–T30, agrégats), L48 (T32–T33, squelette du site). |
| 2026-11-14 20:30 | L46 terminé : spec v2.5, M43 winrate de référence par segment (stratifié selon l'adversaire dans ou hors segment), M44 winrate relatif, `sides_unranked` défini, colonnes `wins_opp_out`/`losses_opp_out` (transmises à L47). Q23, Q24 ouvertes dans la spec. |
| 2026-11-14 21:10 | L47 terminé (d0e21f4) : migration des agrégats et droits `anon` (T28), `tracker.analyze` M28–M34 (T29), `analyze --source j0` (T30, en attente du schéma T31) ; 757 tests verts, 814 avec Postgres. D57. Délégation L49 (T31 : fenêtres, Wilson, M43/M44, signaux, snapshot). |
| 2026-11-14 21:40 | L48 terminé (1c818b9 T32, 5ce6ca5 T33) : référentiel `/cards`, squelette du site Astro (S1–S5 de base, îlot de tri S2, bandeaux, mention Supercell testée contre la spec, contrôle de `dist/`, job CI `site`) ; build et 41 tests vitest verts. Captures téléphone et bureau. |
| 2026-11-14 21:50 | **Pause demandée par l'humain (limites d'utilisation).** L49 (T31) arrêté en cours : travail partiel sauvegardé dans `docs/studio/wip/L49-interrompu.patch` (non appliqué, code de la branche intact). Aucun agent actif. La sonde continue seule via cron-job.org jusqu'au 16/11 vers 08:17 UTC. |
| 2026-11-14 22:00 | Q11 répondue (D58) : CR Meta Tracker, `cr-meta-tracker.vercel.app`. Titre du site à reporter à la reprise (actuellement « Méta des cartes »). |
| 2026-11-14 18:10 | Reprise demandée par l'humain. Sonde : 10 passages horaires consécutifs depuis 08:17 (dernier 17:17), aucun manqué. Relance de L49 (T31) à partir du patch, en mode économe (commits intermédiaires). |
| 2026-11-14 18:50 | L49 terminé (97dfd44, f108ee9) : fenêtres, Wilson, M43/M44, signaux, snapshot `card_snapshot/1` + schéma JSON ; T30, T31 cochées ; 794 tests verts. Délégation L50 (T34 : site aligné sur le schéma, titre CR Meta Tracker, courbes S3). |
| 2026-11-14 19:40 | L50 terminé (e2edbe5, a02a994) : site « CR Meta Tracker », pages S1–S5 complètes sur `card_snapshot/1`, courbes SVG de S3 (usage + bande de Wilson, écart à la référence), fixtures validées par le schéma ; build et 59 tests vitest verts. D59. |
| 2026-11-15 00:35 | Analyse intermédiaire J0 (22 passages, 17 horaires sans trou) : 3 h ne passe plus (4,5 % de manqués), 2 h passe (0,23 %) ; volume 7,7 Mo/jour, pic 42 j ≈ 68 % du quota (J0-10 sous condition). Détail dans `docs/qa/J0_PRELIMINAIRE.md`. |
| 2026-11-15 08:30 | **Campagne J0 close à 24 h** (demande de l'humain). Analyse finale sur 28 passages : rapport `docs/qa/FAISABILITE.md` (L6) et page de restitution publiée. Verdict : go MVP sous deux conditions, cadence 2 h (3 h : 4,5 % de manqués) et empreinte en base réduite (pic 71 % en l'état ; 58 % avec grâce 3 j + classements 7 j). Décisions demandées à l'humain ; l'humain désactive le job cron-job.org de la sonde. |
| 2026-11-15 08:50 | Pilotage repris dans une nouvelle session (branche `ccr-852156d3-i2w7s6`), à la demande de l'humain : fusion de `ccr-2455afad-oxsmjr` et des 5 commits de `main` (sans conflit). D60. Revue J0 : l'humain décide plus tard (Q12). Accord donné pour la fusion sur `main` par une PR quand c'est prêt. |
| 2026-11-15 08:55 | Délégations parallèles, indépendantes de la cadence : L51 → qa-tester (T37, QA du site v1 sur les données J0) ; L52 → gameplay-developer (T35, `site-data.yml`). |
| 2026-11-15 09:30 | L52 terminé (5903ae0) : `site-data.yml` et ses tests, 809 tests verts. Écarts tranchés D61. Point M42 (bandeau de retard calculé au build ou dans le navigateur) transmis au QA (L51). |
| 2026-11-15 10:00 | **Revue J0 faite** (ROADMAP) : go de l'humain, 2 h et grâce 3 j (D62). Jalon MVP ouvert. Délégations parallèles : L53 → game-designer (spec v2.6) ; L54 → game-architect (config, T21, test du gel avant purge). |
| 2026-11-15 13:20 | Les trois lots L51, L53, L54 ont été arrêtés vers 10:10 par la limite d'utilisation (travail partiel conservé sur le disque). Reprise de chacun là où il s'était arrêté après le renouvellement de la limite. |
| 2026-11-15 13:40 | L51 terminé : rapport `docs/qa/SITE_V1.md`, 29 captures ; aucun bloquant ni majeur, 8 bugs mineurs, 9 écarts, tranchés en D63. Bandeau de retard calculé dans le navigateur (M42 conforme). Délégation L55 → gameplay-developer (bugs du site). |
| 2026-11-15 13:50 | L'humain a désactivé le job cron-job.org de la sonde : plus aucun passage J0 (T12 terminée). |
| 2026-11-15 14:00 | L55 terminé (7 commits) : B1–B8 corrigés, astro 7.4.12, build refusé sans `data/` ; 69 tests vitest verts. D64. L54 a commité (95df86b, 257ec87), rapport attendu. |
| 2026-11-15 14:30 | L53 terminé : spec v2.6 relue et acceptée ; garde de gel ajoutée ; D65 (Q25–Q28, écart J0). VISION et ROADMAP alignées sur 2 h et Astro. Consignes complémentaires envoyées à L54 (constantes J0, docstring de `retention`). |
| 2026-11-15 14:35 | Délégations parallèles : L56a → game-designer (spec v2.7) ; L56b → gameplay-developer (site conforme à la spec). |
| 2026-11-15 15:00 | L54 terminé : config à 2 h et grâce 3 j, sonde retirée (T21), gel avant purge vérifié ; 814 tests verts. D66 : aucun jour J0 exploitable, le site sera publié sur les données de collecte. Délégation L57 → gameplay-developer (garde de gel). |
| 2026-11-15 15:30 | L56b terminé (5 commits) : site aligné sur la spec v2.7 en cours ; 77 tests vitest verts. D67 ; compléments envoyés à L57 (cadence dans le snapshot) et L56a (limite de M44). |
| 2026-11-15 15:45 | L56a terminé : spec v2.7 relue et acceptée ; D68. Q25 transmise à L57 ; derniers écarts du site confiés à L58. |
| 2026-11-15 15:55 | Compléments D67 intégrés à la spec v2.7 (cadence dans `thresholds`, limite « niveau des cartes, archétypes » ajoutée à M44, texte de la limite de rang). Q29 et Q30 tranchées en D68, à fermer dans la spec à la prochaine révision. |
| 2026-11-15 16:10 | L58 terminé (2 commits) : site sans écart connu avec la spec v2.7 ; 83 tests vitest verts. Reste L57 avant la PR. |
| 2026-11-15 16:20 | Q1, Q3, Q4 répondues par l'humain (D69) : hypothèses par défaut confirmées. |
| 2026-11-15 16:30 | L'humain a supprimé la variable de dépôt `PROBE_ENABLED`. |
| 2026-11-15 16:50 | L57 terminé (4 commits) : garde de gel, cadence dans le snapshot, Q25 avec sa migration ; 861 tests verts sans base, 932 avec Postgres. D70. Délégations parallèles : L59a → game-designer (spec v2.8), L59b → game-architect (documentation technique). |
| 2026-11-15 17:10 | L59a terminé : spec v2.8 relue et acceptée ; D71. Procédure de rejeu d'un jour sans ligne confiée à L59b. |
| 2026-11-15 17:20 | L59b arrêté par la limite d'utilisation (renouvellement à 18:20 UTC), travail partiel conservé (`docs/ARCHITECTURE.md` en cours). Reprise prévue après 18:20. |
| 2026-11-15 18:45 | L59b terminé : ARCHITECTURE, TASKS, README à jour ; migration relue. D72. PR vers `main` ouverte. |
| 2026-11-15 18:40 | PR #3 fusionnée sur `main` (D73). En attente de l'humain : migrations Supabase, puis premier passage manuel de la collecte. |
| 2026-11-17 10:55 | Migrations 20261114 et 20261115 appliquées par l'humain. Deux passages manuels de collecte verts sur `main` : 19 293 combats, puis 95 nouveaux et 19 170 doublons reconnus (T20, critère de déduplication tenu). En attente : job cron-job.org et `COLLECT_ENABLED`. |
| 2026-11-17 11:05 | L'humain a créé le job cron-job.org de la collecte et `COLLECT_ENABLED = true`. Collecte planifiée en service ; jalon MVP ouvert. |
| 2026-11-17 12:40 | Vercel configuré par l'humain (import, Ignored Build Step, domaine `cr-meta-tracker.vercel.app`, Deploy Hook et secret). Passage planifié de 12:17 UTC absent : vérification du job cron-job.org demandée à l'humain. |
| 2026-11-17 12:50 | Job cron-job.org de la collecte corrigé (401 → en-têtes, fuseau Paris → UTC) ; passage planifié de test vert à 12:42 UTC. Site public prévu le 19/11 après validation du 18/11. |
| 2026-11-17 13:30 | Prévisualisation Vercel sur la fixture (D74) : variable posée par l'humain pour Preview ; `site/README.md` ajouté, ce qui déclenche le build de la branche. |
| 2026-11-17 14:25 | Premier passage automatique à 14:17 UTC (cron-job.org, fuseau UTC) : vert (run 44101419372). Collecte planifiée en régime normal. |
| 2026-11-17 15:00 | Demande de l'humain : design system du site (D75). Délégation L60 → ui-designer, en arrière-plan. |
| 2026-11-17 15:20 | L60 terminé (`6b8b0a0`), vérifié par le director (vitest, contrastes). D76. Délégations parallèles : L61 → qa-tester ; L62 → gameplay-developer. |
| 2026-11-17 15:40 | Q31 répondue (D77) : thème clair + bascule. Délégations parallèles : L63 → ui-designer ; L64 → game-designer. |
| 2026-11-17 16:00 | L62 terminé (`1ff94d6`), vérifié. D78 : taille des étiquettes au bureau ajoutée à L63 (ui-designer). |
| 2026-11-17 16:20 | L64 rendu (spec v2.9, M45) ; D79 : retouches renvoyées au game-designer, consignes transmises au ui-designer (L63). L65 (développeur : texte S5, constantes `SITE_THEME_*`, B11) à lancer après la v2.9 finale. |
| 2026-11-17 16:35 | L64 terminé (GDD v2.9 avec D79), relu et commité. Délégation L65 → gameplay-developer. |
| 2026-11-17 16:55 | L65 terminé (`128a5c8`). `check:dist` échoue sur le travail en cours de L63 (`transparent` → `#0000` pris pour un tag) : consigne envoyée au ui-designer. |
| 2026-11-17 17:30 | L63 terminé (`77e2de3`), vérifié par le director. D80. L66 → game-designer (retouche M45). QA des deux thèmes à lancer après le retour de L61. |
| 2026-11-17 17:45 | L66 terminé (GDD v2.9, D80), relu et commité. |
| 2026-11-17 18:00 | L61 terminé (`c9d7d51`). D81. Délégations parallèles : L67 → ui-designer ; L68 → gameplay-developer. |
| 2026-11-17 18:20 | L68 terminé sans changement (aucun correctif amont). D82 : risque accepté, à surveiller. |
| 2026-11-17 19:00 | L67 terminé (`158b249`), vérifié. D83. Délégations parallèles : L69 → qa-tester (QA finale) ; L70 → gameplay-developer. |
| 2026-11-17 19:30 | L70 terminé (`fb1ae11`, `063ca69`), vérifié. Reste L69 (QA finale). |
| 2026-11-17 19:40 | Pause demandée par l'humain (limite d'usage) : L69 interrompu, à relancer à la reprise. |
| 2026-11-17 | Reprise demandée par l'humain. L69 → qa-tester relancé sur `3cb7c3e`. |
| 2026-11-17 | L69 terminé (`2b1f5a2`) : GO. D84. |
| 2026-11-17 21:05 | PR #5 fusionnée sur `main` (`f8c3200`). D85. |
| 2026-11-17 21:20 | D86. Délégations parallèles : L72 → gameplay-developer ; L73 → ui-designer. |
| 2026-11-17 21:40 | L72 terminé (`7be8cd4`). Chargement des icônes à confirmer sur la prévisualisation Vercel. |
| 2026-11-17 22:00 | L73 terminé (`62b2845`), vérifié. PR vers `main` proposée à l'humain. |
| 2026-11-17 22:30 | PR #6 fusionnée sur `main` (`332fc33`). D87. |
| 2026-11-17 22:45 | Prévisualisation sans icônes : build Vercel sauté (D88). Redéploiement et changement de l'Ignored Build Step demandés à l'humain. |
| 2026-11-17 23:00 | Équipe game-studio mise à jour depuis Mon_equipe_dev (`f41242b`) à la demande de l'humain : parcours joueur (`PARCOURS.md`), canevas Design, script `capture-screens.mjs`. |
| 2026-11-17 23:55 | PR #7 fusionnée sur `main` (`3ee5221`). D89. |
| 2026-11-18 | L'humain a redéployé la prévisualisation Vercel : les icônes des cartes s'affichent (L72, L73 confirmés en conditions réelles). |
| 2026-11-18 | D90. Délégation L75 → game-designer (besoins `J…`) ; L76 → ui-designer ensuite. |
| 2026-11-18 | Déploiement de prévisualisation `00ddaea` en échec (code 128 dans l'Ignored Build Step de D88). D91 : commande corrigée, transmise à l'humain. |
| 2026-11-18 | L75 terminé (GDD v2.10), relu et commité. D92. Délégation L76 → ui-designer. |
| 2026-11-18 | Q32–Q34 répondues par l'humain (D93). |
| 2026-11-18 | L76 terminé (`0041729`). D94. Q35 (R4) et Q36 (R6) posées à l'humain. |
| 2026-11-18 | Retour de l'humain : accueil trop chargé (D95). Délégation L77 → ui-designer. |
| 2026-11-18 | L77 terminé (`c0da73e`) : 3 variantes de l'accueil ; Q37 posée à l'humain. |
| 2026-11-18 | Q37 : variante C choisie (D96). Délégation L78 → game-designer. |
| 2026-11-18 | D97 : étude decks. Délégation L82 → game-architect ; L81 → game-designer après L78 (même propriétaire, en cours sur le GDD). |
| 2026-11-18 | Tour du studio resynchronisée (projet, agents, état) après 3 jours sans mise à jour ; en-tête et prochaines étapes de BOARD rafraîchis. Le director la met à jour à chaque lot (D28). |
| 2026-11-18 | L78 terminé (GDD v2.11), relu et commité. D98. Délégation L81 → game-designer (étude decks). |
| 2026-11-18 | L81 rendu (`docs/etudes/DECKS.md`, volumes [À MESURER] en attendant L82). |
| 2026-11-18 | L82 terminé (`915264f`). D99 : correctif héros, délégations parallèles L84 → gameplay-developer, L85 → game-designer. |
| 2026-11-18 | Redémarrage du conteneur : L84 et L85 interrompus sans rien écrire, relancés. |
| 2026-11-18 | L85 terminé (GDD v2.12, M14), relu et commité. |
| 2026-11-18 | CI `site` rouge depuis la spec v2.11 (D100) : L86 → gameplay-developer. |
| 2026-11-18 | L86 terminé (`2cc575c`) : CI du site réparé. |
| 2026-11-18 | L84 terminé (`c1ce0ad`, `5162f2e`), vérifié. D101. PR vers `main` et réparation proposées à l'humain. |
| 2026-11-18 | PR #8 fusionnée (`158bfe6`). Réparation lancée en simulation. |
| 2026-11-18 08:30 | Réparation D99 exécutée sur Supabase (D103). Contrôle d'idempotence en simulation lancé. |
| 2026-11-18 08:37 | Contrôle d'idempotence (run 44267952395) : 39 974 combats ok, 0 correction, statistiques inchangées. Réparation D99 close. |
| 2026-11-18 | L88 : canevas Design publié (5 écrans). D104. |
| 2026-11-18 | Demande de l'humain : vision decks sur le canevas. L83 → ui-designer. |
| 2026-11-18 | L83 terminé : vision decks publiée sur le canevas (rangée 3). Q51 posée. |
| 2026-11-18 | Q51 répondue : navigation enrichie pour les decks (D105). |
| 2026-11-18 | D106 : exploration de refonte du front (test). L89 → ui-designer. |
| 2026-11-18 | Canevas dédié à la refonte créé à la demande de l'humain : https://claude.ai/artifact/VyJ2RZVfm9k4mQeiGokjoP ; consigne de L89 modifiée en conséquence. |
| 2026-11-18 | L89 terminé et publié sur le canevas de refonte. Décision reportée à la discussion avec l'humain (D106). |
| 2026-11-18 | Job cron-job.org de `site-data.yml` (03:50 UTC) créé par l'humain. Sans `SITE_DATA_ENABLED`, il est sauté. |
| 2026-11-19 04:10 | Vérifications d'ouverture : job cron-job.org de `site-data.yml` déclenché à 03:50 UTC (run 44454239866, sauté faute de `SITE_DATA_ENABLED`, comme prévu) ; 12/12 passages du 18/11 verts ; `quality_daily` 2026-11-18 **valide** (ok=12/12, 0 créneau manqué). Avertissement `DB_DAYS_TO_WARN_MIN` : seuil d'alerte de taille de base atteint dans ≈ 22 jours (vers le 11/12), juste après la purge prévue le 10/12 → Q14 à surveiller. En attente : `SITE_DATA_ENABLED = true` (humain). |
| 2026-11-19 12:17 | Site public ouvert (D107). |
| 2026-11-19 | D108 (pondération des parties, décision de l'humain). Délégations parallèles : L90 → game-designer (spec v2.13), L91 → game-architect (migration 4, schéma). |
| 2026-11-19 | L90 terminé (GDD v2.13), relu, commité. D109. Q52, Q53. |
| 2026-11-19 | L91 terminé (`626eb36`, non poussé jusqu'à L92, D110). Délégation L92 → gameplay-developer. |
| 2026-11-19 | Q53 répondue : (b) (D111). L96 → game-designer (spec v2.14). |
| 2026-11-19 | L96 terminé (GDD v2.14), relu et commité (non poussé avant L92, D110). |
| 2026-11-19 | L92 terminé, vérifié ; tout poussé (D110 levé). D112. Délégations parallèles : L93 → gameplay-developer (site), L94 → game-artist (vidéos). |
| 2026-11-19 | L94 terminé (`2f71453`), vidéos rendues. |
| 2026-11-19 | L93 terminé. D113. L97 → qa-tester (T59). |
| 2026-11-19 | L97 terminé (QA GO, D114). L98 : corrections parallèles (développeur, architecte, designer). |
| 2026-11-19 | L98c terminé (GDD v2.15), relu ; D115 ; L98d → gameplay-developer (site). |
| 2026-11-19 | L98a terminé (`f891022`), vérifié. |
| 2026-11-19 | L98d terminé (`7814182`). Chantier pondération complet : PR à ouvrir pour relecture de l'humain. |
| 2026-11-19 | PR #9 ouverte (pondération), en attente de la relecture de l'humain. |
| 2026-11-19 22:10 | Bascule de la pondération faite (D116). 2e exécution de contrôle lancée. Vidéo : l'humain a vu la version paysage (noms anglais, icônes génériques) ; la version portrait est correcte ; suppression de la paysage proposée. |
| 2026-11-19 | Version paysage de la vidéo supprimée à la demande de l'humain (seule la version portrait `motion/portrait/` est gardée). |
| 2026-11-19 | Vidéo portrait mise à jour avec les chiffres pondérés (`b768fb4`) : La bûche 8e, Sorcier de glace 9e ; fin « 36,1 % », 10 910 decks pondérés. |
| 2026-11-19 | Vidéo portrait simplifiée à la demande de l'humain (`0427d5b`) : plus de scène de pondération ; 21 916 parties → 36 106 decks joués (2 decks / 1 deck) ; tuile Decks retirée. |
| 2026-11-20 | Publication de 03:50 UTC réussie (run 44670432265, D = 19/11 valide, commit `58505c7`) ; l'humain a constaté un retard d'affichage, résolu de son côté, site à jour. |
| 2026-11-20 | Vidéo du 19/11 avec évolutions depuis le 18/11 (`889d5c1`) : une seule variation hors marge (évolution du Canon 73,1 → 77,7 %), Flèches/Canon et Fournaise/Sorcier de glace échangent leur place. |
| 2026-11-21 | Reprise. Délégations parallèles : L79 → gameplay-developer, L80 → ui-designer (D117). Vidéo du 20/11 en cours (game-artist). |
| 2026-11-21 | « Stop » de l'humain : L79, L80 et la vidéo du 20/11 arrêtés ; travail en cours laissé non commité dans l'arbre de travail. |
| 2026-11-29 | Illustrations de toutes les cartes du catalogue (`data/cards/catalog.json`) ajoutées à `motion/portrait/img/` depuis RoyaleAPI/cr-api-assets : 159 nouvelles (cartes, `-ev1`, `-hero`), 170 au total. Ronin, Minion Giant et 14 variantes évo/héros ajoutées ensuite depuis api-assets.clashroyale.com (autorisé par l'humain), mises au format 302×363 ; 186 images au total. |
| 2026-11-29 | Toutes les illustrations de `motion/portrait/img/` (186) remplacées par les fichiers officiels `api-assets.clashroyale.com` (285×420, non retouchés) ; les pages des vidéos dessinent les cartes à ce ratio (hauteur inchangée). MP4 existants non regénérés. |
| 2026-11-29 | Vidéo du 25/11 (évolution vs 24/11) : nouvelle mise en page « zone sûre TikTok » demandée par l'humain (rien sous y = 1480, contenu centré à gauche des boutons, variation de rang à droite du badge, variation d'usage à droite du pourcentage). Entrées : Mère sorcière (#7), Bouliste (#10) ; sorties : Fournaise, Sorcier de glace. |
| 2026-11-29 | Vidéos du 26, 27 et 28/11 (zone sûre TikTok) : même Top 10 qu'au 25/11, Squelettes n°1 ; collecte en baisse le 27/11 (17 487 parties, −16,7 %) et le 28/11 (16 802). |
| 2026-11-29 | Dépôt passé en public (D118) ; historique vérifié sans secret. `main` avancé jusqu'à `812b923`. |
| 2026-11-29 | Flash Bourse du Méta : 3 images clés (hausse n°1, baisse n°1, tableau) sur les données 19–21/11 → 26–28/11 (`motion/bourse/semaine.py`), en attente de validation de l'humain. Polices Oswald et JetBrains Mono (OFL) ajoutées. |
| 2026-11-29 | Flash Bourse du Méta, semaine du 22 au 28/11 : vidéo complète (84 s, `motion/bourse/flash_bourse_2026-11-28.mp4`), bande-son générée (`audio.py`) ; « À suivre » Poison vs Foudre (choix éditorial, option `--a-suivre`). |
| 2026-11-29 | « Le Top 10 du jour » en plateau (D119) : art de la Biche et du studio reçus ; données `motion/top10/jour.py` (identiques à la vidéo portrait du 28/11), page `journal.html`, 3 images clés en attente de validation. |
| 2026-11-29 | Vidéo du 28/11 refaite en plateau (« Le Top 10 du jour », la Biche, 84 s) : `motion/top10/top10_du_jour_2026-11-28.mp4` remplace `motion/portrait/top10_cartes_top1000_portrait_2026-11-28.mp4` (supprimée à la demande de l'humain ; la page source portrait reste). Correctif des bulles (retour à la ligne avant « ! ») aussi dans le Flash. |
| 2026-11-29 | Méthode de fabrication des vidéos : skill `/video`, script `motion/fabriquer.sh` (données, contrôles, aperçu, bande-son, rendu), pages paramétrables par date (`?d=`). Testé : aperçus Top 10 du 27 et du 28/11, Flash du 28/11 ; données régénérées identiques. |
| 2026-11-29 | Flash du 22–28/11 refait : baisses d'abord (l'Ours), puis hausses (le Taureau), la n°1 des hausses en clôture ; deux relais ; accroche « réponse à la fin de l'émission ». 95,5 s, rendu avec `motion/fabriquer.sh`. |
| 2026-11-29 | Labo de Démolition (D120–D122) : familles, noms FR des 26 win conditions (`motion/cartes.json`), script `motion/labo/weekend.py` testé sur le week-end du 21–22/11 (toutes les victoires dans la marge). Prompts du plateau et du Tigre donnés à l'humain ; page vidéo en attente de l'art. |
| 2026-11-29 | Labo de Démolition : art du Tigre (11 poses) et plateau à gyrophares ; page `motion/labo/labo.html` (générique boule de démolition, 3 familles, bilan, sources) ; vidéo du week-end 21–22/11 (65 s). Skill `/video` étendu à `labo`. |
| 2026-11-30 | Top 10 du jour du 29/11 (88 s) : Squelettes toujours n°1 (34,4 %) ; Électrocution passe devant Chevalier (4e/5e), La bûche devant Mère sorcière (7e/8e) ; aucune entrée ni sortie ; 16 389 parties (−2,5 %). |
| 2026-11-30 | Calendrier D123 : Labo le lundi, Flash le mardi sur la semaine lundi → dimanche (fenêtres de 7 jours, courbe sur 14 jours, semaine précédente incomplète signalée). Aperçu du Flash 23–29/11 vérifié (non rendu). Nom FR ajouté : Chauves-souris ; « Minion Giant » sans nom FR (question à l'humain). |
| 2026-11-30 | Labo du week-end 28–29/11 (65 s) : Cimetière seul démolisseur (60,2 % de victoires, hors marge) ; Bulldozers 43 %, Béliers 43 %, Artificiers 36 % des decks. Bilan réorganisé (chiffres qui se chevauchaient, 3e ligne sous les oreilles du Tigre), émission du 21–22/11 refaite. Nom FR : Gargouille géante. |
| 2026-11-30 | Générique du Top 10 reconnaissable dès la 1re image (spectateurs qui décrochent vers 5 s) : titre « CLASH / ROYALE » dans l'esprit du jeu (argent et or, contour épais ; ni logo ni blason officiels), éventail des 5 premières cartes du jour, plus de fondu au noir. Vidéo du 29/11 refaite. |
| 2026-11-30 | D124 appliquée aux trois génériques (Top 10, Flash, Labo) ; Labo 21–22/11 et 28–29/11 refaits. Flash 22–28/11 non refait (calculé avec l'ancienne méthode sur 3 jours) : le prochain Flash (23–29/11) aura le nouveau générique. |
| 2026-11-30 | Bizarreries du mois (D125) : art de la Fouine et du cabinet ; `motion/curios/` (données, page, bande-son) ; vidéo de novembre (64 s) : Machine gobeline la moins jouée (0,04 %), Gargouille géante gagne plus que Flèches (58,2 % vs 56,4 %), Bélier de combat en évolution 100 % du temps vs Esprit de glace 3,8 %. Noms français officiels (D126). |
| 2026-11-30 | Bizarreries de novembre refaites au nouveau format (D127, 57,5 s) : énigme Chevaucheur de cochon ou Cimetière (réponse : Cimetière, 58,6 % contre 55,7 %) ; surcotée : Flèches (n°6 des plus jouées, 19,9 %, 0,9 pt sous la moyenne) ; secret des pros : Esprit de feu (8,7 % dans le Top 100 contre 4,2 % dans le Top 1000, ×2,0). |
| 2026-11-30 | Bizarreries de novembre : énigme changée (D128) → Squelette géant (58,1 %) contre Chevaucheur de cochon (55,7 %), vidéo refaite. |
| 2026-11-30 | Bizarreries de novembre : 3e bizarrerie (Géant évolué, `--evo 26000003`), textes centrés sur l'écran, 69,5 s (D129). |
| 2026-12-03 | Top 10 du 02/12 (88 s) : Squelettes toujours n°1 (35,4 %) ; entrée de Sorcier de glace (n°9, 15,6 %) ; sortie de Bouliste (11e) ; Chevalier +3,0 pt (n°4) ; 32 194 decks (−6,7 %). |
| 2026-12-03 | Nouvelle émission « Le Diagnostic du Dr Moustache » (D130), 1er épisode (saison 2026-11, 87,5 s) : 3 nerfs au bloc (Gargouille géante +2,3 pt, Sorcier de glace héros +2,2 pt, Cimetière +1,7 pt) et 2 buffs au cabinet (Golem −2,1 pt, Golem élixir −2,8 pt) ; 11 candidats nerf et 9 candidats buff selon la règle. Tableau des win conditions en cadrans publié à part (artefact). |
| 2026-12-03 | Diagnostic du Dr Moustache refait : 14 poses de la Docteure (tenue de bloc, tampon, stéthoscope) puis message « notre proposition, pas une annonce de Supercell » rendu explicite partout (D131), 92,5 s. |
| 2026-12-04 | Top 10 du 03/12 (88 s) : Squelettes toujours n°1 (34,4 %) ; entrées de Mamie sorcière (n°9) et Bouliste (n°10) ; sorties de Sorcier de glace (12e) et Tornade (11e) ; Boule de feu monte n°3 (+2) ; 31 103 decks (−3,4 %). Bulles : la ponctuation ne passe plus seule à la ligne, nombre et mot insécables. |
| 2026-12-04 | Top 10 : le récapitulatif final dit aussi quelles cartes sortent du Top 10 (panneau « SORTENT DU TOP 10 » avec cartes et « n°X → Ye », bulle de la Biche ; « Aucune sortie » sinon) (D132). Top 10 du 03/12 refait, 90,9 s. |
| 2026-12-04 | Top 10 du 03/12 refait **avec la voix de la Biche** (Piper, Jessica +18 %, D133), 96,2 s. |
| 2026-12-04 | Top 10 du 03/12 refait : la Biche dit des phrases naturelles, distinctes des bulles (D134), « une place », 104,7 s. |
| 2026-12-04 | Top 10 du 03/12 refait avec la diction fluide (réglage C, D135), 109,8 s. |
| 2026-12-04 | Top 10 du 03/12 refait avec l'intonation en relief (D136), 109,4 s. |
| 2026-12-04 | Top 10 du 03/12 refait sans le relief d'intonation (D137, retour au réglage C). |
| 2026-12-05 | Top 10 du 04/12 (117,9 s, voix ponctuée D138) : Squelettes toujours n°1 (33,4 %) ; retours de Sorcier de glace (n°10) et Tornade (n°9) ; sorties de Mamie sorcière (12e) et Bouliste (11e) ; Canon +1 (n°6), La bûche −1 (n°7) ; 33 886 decks (+8,9 %). |
| 2026-12-05 | Demande de l'humain : archivage des saisons. État relevé (purge de novembre le 10/12, archive brute complète, decks non conservés) ; proposition « bilan de saison » soumise (Q55, L99). Aucun lot lancé. |
| 2026-12-05 | Q55 validée (D139). Lancés en parallèle : L100 (game-designer, spec du bilan de saison) et L101 (game-architect, étude technique). |
| 2026-12-05 | L100 terminé : spec v2.16 (§10 bis bilan de saison, M49–M60). Relue ; écarts tranchés D140. L101 toujours en cours. |
| 2026-12-06 | L101 coupé le 05/12 par la limite hebdomadaire d'API (rien d'écrit) ; relancé le 06/12 après la remise à zéro, avec la spec v2.16 et D140. |
| 2026-12-06 | Contrôle de l'archive brute de la saison 2026-11 avant la purge du 10/12 : 230 passages (run-1 à run-230) dans `archive-2026-11` (164) et `archive-2026-12` (66), aucun numéro manquant, aucun écart > 3 h entre passages ; 12 passages/jour sauf le 17/11 (début, 8) et le 06/12 (en cours). Purge sans risque pour le rejeu. |
| 2026-12-06 | L101 terminé (étude technique, mesures réelles). Arbitrages D141. Lancés en parallèle : L102 (game-designer, spec v2.17) et L103 (game-architect, architecture, TASKS, migration 5). |
| 2026-12-06 | L102 terminé : spec v2.17 relue, arbitrages D142. L103 (architecte) en cours. |
| 2026-12-06 | L103 terminé (architecture, T60–T70, migration 5) ; D143. Lancés en parallèle : L104 (spec v2.18), L105 (T70), L106 (T60). |
| 2026-12-06 | L104 terminé : spec v2.18 relue (D143 reporté). L105 (T70) et L106 (T60) en cours. |
| 2026-12-06 | L105 terminé (T70, `db-size.yml`). En attente de l'accord de l'humain pour une PR vers `main`. L106 (T60) en cours. |
| 2026-12-06 | L106 terminé (T60) ; D144. Lancés en parallèle : L107 (T61) et L108 (T64). PR vers `main` en attente de l'accord de l'humain. |
| 2026-12-06 | L108 terminé (T64). T65 (garde) non lancé tant que la PR de T70 n'est pas décidée : la branche ne doit jamais porter T65 sans T67 vers `main`. |
| 2026-12-06 | L107 terminé (T61) ; D145. Lancé : L109 (T62). |
| 2026-12-06 | L109 terminé (T62) ; D146. Lancés en parallèle : L110 (T63), L111 (spec v2.19), L112 (maintenance architecte). |
| 2026-12-06 | L111 terminé : spec v2.19 relue. L110 (T63) et L112 (architecte) en cours. |
| 2026-12-06 | L112 terminé (maintenance d'architecture). T63 prévenu de la clé de config. |
| 2026-12-06 | L110 (T63) coupé par la limite d'API de 5 h ; reprise de l'agent prévue après 16:00 UTC. |
| 2026-12-06 | L110 terminé (T63) ; D147. Reste : correctif D147 (2), T65+T67 (ensemble), T66 (novembre, après le 10/12), T68, T69. PR vers `main` toujours en attente de l'humain. |
| 2026-12-06 | Accord de l'humain : PR #18 ouverte vers `main` (bilan de saison 1/2). |
| 2026-12-06 | PR #18 fusionnée (`949d1b0`) sur accord de l'humain. Branche repartie de `main`. Lancé : L114 (T66 workflow, D147 (2), jsonschema). T65+T67 ensuite, dans une PR séparée. |
| 2026-12-06 | L114 terminé ; D148. En attente de l'accord de l'humain pour la PR 2 (workflow du bilan, sans T65). |
| 2026-12-06 | Migration 5 (`season_summary`) appliquée par l'humain sur Supabase ; contrôle : 9 colonnes, RLS activée, 0 politique, `anon` sans lecture. |
| 2026-12-07 | Top 10 du 05/12 (114,1 s) : Squelettes toujours n°1 (34,4 %) ; entrée d'Esprit de glace (n°10) ; sortie de Tornade (11e) ; Chevalier monte n°3 (+1, +2,5 pt), Boule de feu recule n°4 ; 37 785 decks (+11,5 %). |
| 2026-12-07 | Top 10 du 06/12 (117,2 s) : Squelettes toujours n°1 (35,8 %, +1,4 pt) ; entrée de Bouliste (n°10) ; sortie d'Esprit de glace (12e) ; Boule de feu reprend la n°3 (+1, +2,6 pt), Chevalier n°4 ; 44 103 decks (+16,7 %). |
| 2026-12-07 | Labo de Démolition : voix du Tigre (« Tom », validée par l'humain) et texte oral distinct des bulles (D149). Labo du week-end 5–6/12 (92,9 s) : n°1 Géant (10,3 %), Bélier de combat (10,4 %), Fût à gobelins (10,7 %) ; aucune win condition ne gagne nettement plus que les autres ; 48 804 parties. |
| 2026-12-08 | Top 10 : nouvelle formule (D150 : plus de méthode au début, chiffres du jour dans le résumé final ; accord sur le premier mot ; « Roi des barbares »), testée sur le 06/12. |
| 2026-12-08 | Top 10 du 07/12 « spécial rush final » (120,6 s, D151) : tranche 0 h – 8 h UTC, fin de la saison de novembre (journée invalide : changement de saison). Squelettes n°1 (34,7 %) ; Esprit de glace revient n°9, Sorcier de glace sort (13e) ; Boule de feu n°3 (+3,1 pt) ; 18 655 decks en 8 h. Correctif : la carte sortante transparaissait sous les chiffres (opacité). |
| 2026-12-08 | Illustration **provisoire** du Roi des barbares (`motion/portrait/img/barbarian-king.png`) : capture d'écran fournie par l'humain, goutte d'élixir retirée (cadre reconstruit en miroir), fond détouré, 285 × 420 au cadre champion ; listée dans `PROVISOIRES.txt` : `fabriquer.sh` retente la source officielle (404 aujourd'hui) et la remplace dès qu'elle répond. Écart à vérifier : la capture montre 4 élixir, l'API 7. |
| 2026-12-08 | Roi des barbares : illustration provisoire refaite depuis la fiche de la carte dans le jeu (capture de l'humain) ; nom et coût confirmés en jeu (« Roi des barbares », 7 élixir, comme l'API). Toujours dans `PROVISOIRES.txt` en attendant l'image officielle. |
| 2026-12-09 | Nouvelle émission « Les Pionniers de la saison » (D152). Épisode du 08/12 (55,6 s) : 72 joueurs classés à 22 h 18 ; Roi des barbares dans 8,9 % des decks (1,6 % le 7 sur 16 h) ; compagnons Fût à barbare 36 %, Électrocution 32 %, Fantôme royal 31 %, Squelettes 28 %, Chauves-souris 28 % ; évolution de la Reine des archères : pas encore de données. 2 505 parties, 5 010 decks. |
| 2026-12-10 | Pionniers du 09/12 (57 s) : 360 joueurs classés à 22 h 18 ; Roi des barbares dans 5,7 % des decks (8,5 % le 8 : recul) ; compagnons Électrocution 46 %, Cavabélière 45 %, Voleuse 41 %, Fût à barbare 35 %, Fantôme royal 31 % ; **évolution de la Reine des archères arrivée** : 87 % de ses decks, Reine dans 23,8 % des decks. 10 734 parties, 21 468 decks. Illustration officielle du Roi des barbares publiée : téléchargée par le script, la provisoire est retirée. Phrase du Roi selon le sens de la courbe (monte / recule). L'image officielle de la Reine évoluée n'est pas encore publiée (image normale + badge « ÉVOLUTION »). |
| 2026-12-15 | Top 10 du jour du 14/12 (113 s) : Reine des archères garde la n°1 (44,3 %, +4,1 pt), podium inchangé (Squelettes 39,7 %, Fût à barbare 28,1 %) ; **entrée** de Flèches (n°8, 19,3 %) ; **sortie** d'Esprit de glace (12e) ; Canon −2 places, Électro-esprit +1. 22 088 parties, 32 973 decks (−3,9 %). Nom FR « Néant » (Void, sort, id 28000023) ajouté à `motion/cartes.json` (confirmé par l'humain) ; accord corrigé : « Flèches font leur entrée ». |
| 2026-12-15 | La Compo du jour du 14/12 (67,3 s, voix clonée du Coach) : Squelettes, Fût à barbare, Chevalier (évo), Sorcier de glace, Cabane de gobelins, Fournaise (évo), Poison, Cimetière — 3,3 élixir. 373 parties dans le Top 1000 (34 joueurs), 58 % de victoires ; 55 % sur 7 jours (2 489 parties). Forces : Molosse de lave 71 %, Ballon 70 %, Golem élixir 66 % ; faiblesses : Squelette géant 44 %, Cavabélière 48 %. |
| 2026-12-15 | Top 10 du 14/12 refait avec la voix clonée de la Biche (D161) : 15 répliques, 122 s. Inchangé : Reine des archères n°1, Flèches entre (8e), Esprit de glace sort (12e). |
| 2026-12-15 | Top 10 du 14/12 refait au format court TikTok (essai v6 repris de claude/bold-euler-75v1xg) avec la voix clonée de la Biche : 93 s, accroche carte mystère (Reine des archères, 66,4 % du Top 100), plus grosse hausse hors Top 10 : Méga chevalier. |
| 2026-12-16 | Top 10 du 15/12 (128 s, voix clonée de la Biche) : Reine des archères garde la n°1 (45,0 %). Entrées : Voleuse (10e) et Boule de feu (9e) ; sorties : Cochons royaux (11e) et Canon (15e). Néant +2 (4e). 29 402 parties, 43 278 decks (+31 %). |
| 2026-12-16 | La Compo du jour du 15/12 (80 s, voix clonée du Coach, premières transitions variées D163 ; refaite le 16/12 : grondement à 0:07 corrigé, accroche revue, D164) : Malédiction gobeline, Rage, Armée de squelettes (évo), Golem élixir, Roi squelette, Sorcière de la nuit, Néant, Sorcière (évo) — 3,5 élixir. 920 parties (115 joueurs), 55 % ; 54 % sur 7 jours (6 923 parties). Forces : Trois mousquetaires 89 %, Sapeurs 77 %, Fût à squelettes 67 % ; faiblesses : Électro-géant 23 %, Ballon 34 % ; variante Flèches pour Rage 53 %. |
| 2026-12-16 | Top 10 du 15/12 refait au format court, désormais le format du Top 10 (D165) : 92 s, voix clonée de la Biche. Accroche carte mystère (Reine des archères, 67,7 % du Top 100, 5e jour en tête) ; entrées : Voleuse (10e), Boule de feu (9e) ; sorties : Canon, Cochons royaux ; hausse hors Top 10 : Tour à bombes (38e). Bruits dans les pauses effacés (n°1, n°5). |
| 2026-12-17 | Top 10 du 16/12 (format court, 89 s, voix clonée de la Biche) : Reine des archères n°1 pour le 6e jour (40,2 %, −4,8 pt ; 50,7 % du Top 100). Accroche : Fantôme royal entre directement 7e (+2,1 pt) ; entre aussi Électrocution (9e) ; sorties : Électro-esprit, Boule de feu ; Néant monte 3e ; hausse hors Top 10 : Cavabélière (14e). Oral : accord « Squelettes restent deuxièmes ». |
| 2026-12-17 | La Compo du jour du 16/12 (73 s, voix clonée du Coach) : Esprit de guérison, Électrocution, Ronces, Tornade, Mini P.E.K.K.A (héros), Géant (évo), Sorcier (évo), Zappy — 3,6 élixir. 384 parties (37 joueurs), 56 % hier mais 49 % sur 7 jours (3 220 parties) : conclusion « plus serré sur la durée, hier il était en forme » (D166). Forces : Électro-géant 72 %, Golem 69 %, Trois mousquetaires 69 % ; faiblesses : Fût à gobelins 31 %, Géant royal 33 % ; pas de variante gagnante. |
| 2026-12-18 | Top 10 du 17/12 (format court, 85 s, voix clonée de la Biche) : **nouveau n°1, Squelettes** (36,7 % ; 49,4 % du Top 100), fin de règne de la Reine des archères après 6 jours en tête depuis le début de saison (2e). Entrée : Canon (+4 pt) ; sortie : Voleuse ; Fût à barbare 3e, Chevalier 5e ; hausse hors Top 10 : Roi des barbares (20e). Accroche « nouveau n°1 » avant la carte mystère (D167). |
| 2026-12-18 | **Dr Moustache – spécial urgences** (D168, 88 s, 1re émission avec la voix clonée de la Chatte) : équilibrage d'urgence de Supercell du 16/12. Accroche avant le générique : la Reine des archères n'est plus la carte la plus jouée. Reine des archères évoluée (archères furtives sans bonus de vitesse d'attaque) : 42,2 % → 32,8 % des decks (n°1 → n°2), victoires +1,5 pt → −1,1 pt (trop forte → normale). Roi des barbares (dégâts 384 → 419, vitesse 1,5 s → 1,4 s, capacité sur les tours 563 → 419 ; +17 % de dégâts par seconde) : 2,9 % → 10,4 % (n°82 → n°20), −5,3 pt → −0,7 pt (trop faible → normale). Avant 13–15/12, après 17/12 seulement : « à confirmer ». Un bruit dans une pause effacé (mal0). |
| 2026-12-18 | **Flash Bourse du Méta au nouveau format** (D169, D170), période du mardi 8/12 au lundi 14/12 (4 jours valides, 11–14/12) comparée à la dernière semaine de la saison de novembre (30/11–6/12). Accroche : une carte a vu son usage multiplié par plus de 11 ; générique court ; voix clonées du Taureau et de l'Ours, vérifiées une à une par Whisper (référence du Taureau raccourcie au passage le mieux articulé). Carte mystère : Reine des archères 3,5 % → 39,8 % (×11,4). Hausses : Néant +21,6 pt, Cochons royaux +12,5 pt, Cavabélière, Électro-esprit ; baisses : Sorcier de glace −10,6 pt, Mamie sorcière, Bouliste, Fournaise, Boule de feu. |
| 2026-12-18 | La Compo du jour du 17/12 (81 s, voix clonée du Coach) : Squelettes, Chauves-souris (évo), Fût à barbare, Canon (évo), Chevalier, Sorcier de glace (héros), Gargouille géante, Foudre — 3,0 élixir. 906 parties hier (99 joueurs, dont SWAN, 72e mondial), 57 % hier et 57 % sur 7 jours (3 028 parties). Forces : Golem élixir 75 %, Fût à squelettes 74 %, Sapeurs 72 % ; faiblesses : Molosse de lave 25 %, Mortier 44 % ; variante : La bûche à la place du Fût à barbare (59 %). |
| 2026-12-20 | **Les Paris du Patch – le verdict** (D171, 103 s, 1re émission avec la voix clonée de la Renarde, vérifiée par Whisper) : les 3 paris du 01/12 vérifiés sur la 1re semaine complète du patch (11–17/12, Top 1000). Accroche avant le générique : « 1 gagné, 1 perdu… et 1 annulé par Supercell ». Sorcier de glace héros : 16,0 % → 4,1 % des decks mais encore +1,7 pt (pari « sous +1,0 pt » perdu) ; Valkyrie héros : 8,9 % → 4,3 % (pari « sous 6,9 % » gagné, nerf adouci dans la liste finale) ; Géant royal : buff retiré de la liste finale, pari annulé (−0,6 pt, aurait été perdu). Paris du Patch rapatriés de la branche ccr-f1943fb8-6z5nbl. |
| 2026-12-20 | **Les Paris du Dimanche, épisode de lancement** (D172, 94 s, voix clonée de la Renarde) : semaine 13–19/12, 376 046 decks du Top 1000. Pari 1 (ça va monter) : deck Gargouille géante au-dessus de 0,77 % (usage ×5,2 en fin de semaine) ; pari 2 (ça va baisser) : deck Sapeurs sous 1,38 % (n°9, 48,7 % de victoires) ; pari 3 (audacieux) : deck Électro-géant au-dessus de 0,62 % (0,41 %, 56 %). Vérification sur le 20–26/12, verdict le 27/12. |
