# Tableau de bord du studio

- **Projet :** Clash Royale Meta Tracker — détecter tôt les cartes et les decks qui montent, à partir du Top 1000
- **Jalon en cours :** MVP — Collecte fiable (collecte en service depuis le 2026-11-17) ; site v1 public le 2026-11-19
- **Phase :** site v1 prêt pour l'ouverture (design system v1.3 sur `main`) ; nouvel accueil (variante C) en spécification ; étude decks (v0.3/v0.4) en cours
- **Version de la spec (`docs/GDD.md`) :** v2.11
- **Écarts spec non tranchés :** 0
- **Lancer :** `python -m pytest` ; site : `cd site && npm ci && SITE_ALLOW_FIXTURE=1 npm run build && npm run preview`
- **Dernière mise à jour :** 2026-11-18 UTC (L78 spec v2.11 et L82 étude decks en cours)

## Lots
| Lot | Contenu | Agent | Statut | Résultat / preuve |
|-----|---------|-------|--------|-------------------|
| L1 | Vision, roadmap, orientation technique | director | fait (proposition) | `VISION.md`, `ROADMAP.md`, D1–D4 |
| L2 | Spec J0 + MVP : définition d'un combat, clé de dédup, champs normalisés, métriques de qualité | game-designer | fait | `docs/GDD.md` v1, M1–M26, relue par le director ; écarts tranchés D8–D13 |
| L3 | Architecture détaillée, `docs/TASKS.md`, squelette `tracker/`, workflows, schéma SQL | game-architect | fait | 26 tests verts (`pytest`), migration testée sur Postgres 16 local ; écarts tranchés D14–D18 |
| L3b | Spec v1.1 (D14) | game-designer | fait | `docs/GDD.md` v1.1 relue ; questions tranchées D19–D20 |
| L11 | Alignement config/migration/workflow (D19, D20) | game-architect | fait | 210 tests verts ; migration réappliquée sur Postgres 16 local |
| L9 | Vague 1a : T1 normalisation, T3 politique API, T7 archive | gameplay-developer | fait | 106 tests (pytest vert) ; écarts tranchés D21–D22 (correction du plafond du backoff à faire avec T4) |
| L10 | Vague 1b : T8 métriques de qualité, T13 FileStorage | gameplay-developer | fait | 68 tests verts (+23 Postgres sautés sans base) ; écarts tranchés D23 |
| L12 | Spec v1.2 : D19–D23 (bornes, rejets M7, plafond M5, 404, collation, `job_finished_at`) | game-designer | fait | `docs/GDD.md` v1.2, §4.6 bornes de statut ; D24 |
| L16 | Maintenance : ARCHITECTURE §4 (D22) et §5 (D23), en-têtes de version, migration `double precision` (D25), `ROLLING_DAYS`/`DAYS_PER_MONTH` dans config (D26), cocher T2/T4/T14/T16 dans TASKS | game-architect | fait | 378 tests verts sans base, 407 avec Postgres 16 ; T16b ajoutée à TASKS |
| L13 | Vague 2a : T2 niveaux/variantes, T4 ApiClient + fake_api, correction D22 | gameplay-developer | fait | suite complète verte ; tests D22, D24 (404) et non-fuite du jeton présents. Rapport perdu au redémarrage du conteneur : pas d'écarts remontés |
| L14 | Vague 2b : T14 PostgresStorage + Protocol D23 + job CI Postgres | gameplay-developer | fait | 343 tests verts avec Postgres 16 local, 0 sauté ; job CI pas encore exécuté sur GitHub ; D25 |
| L15 | Vague 2c : T16 agrégat quotidien M26 | gameplay-developer | fait | 37 tests verts ; D26 |
| L4 | Accès API depuis GitHub Actions (clé, proxy RoyaleAPI, secret `CR_API_TOKEN`) | humain (guidé par director) | fait (non vérifié) | Secret ajouté par l'humain le 2026-11-14 ; vérification au premier passage réel (T10) |
| L5 | Script + workflow de faisabilité (`workflow_dispatch`), mesures | gameplay-developer | fait | couvert par L20 (T9), L21 (`probe.yml`) et L24 (T10) |
| L6 | Rapport de faisabilité | director (à la place du QA) | fait | `docs/qa/FAISABILITE.md` : go sous conditions (2 h ; grâce 3 j + classements 7 j) |
| L7 | Projet Supabase + schéma (MVP) | humain + game-architect | fait | projet créé, secret `SUPABASE_DB_URL` ajouté, 5 tables créées par l'humain. Connexion depuis GitHub Actions à vérifier au premier passage MVP (T20) |
| L8 | Tâche planifiée Claude du rapport quotidien | director | à faire (v0.2) | |
| L17 | Vague 3 : T5 classement, T6 battlelogs en parallèle (chemin critique J0) | gameplay-developer | fait | 22 tests `test_fetch` verts, suite verte ; D27 |
| L19 | Correctif `TokenBucket` (D27 (4)) ; cocher T5/T6/T16b dans TASKS à la prochaine maintenance de l'architecte | gameplay-developer | fait | 443 tests verts ; plus de boucle à 1e6–1e9 req/s (tests de non-régression) |
| L20 | T9 : un passage de sonde (`python -m tracker.probe run`) | gameplay-developer | fait | 455 tests verts ; 12 tests de sonde (dont non-fuite du jeton, 1 000 joueurs simulés) ; D29 |
| L21 | `timeout-minutes: 40` sur les workflows (D29) ; cocher T5, T6, T9, T16b dans TASKS | game-architect | fait | 456 tests verts ; `probe.yml` relu et conforme ; test « timeout du job > RUN_TIMEOUT_MIN » |
| L22 | T11 : analyse des passages J0 (`probe analyze`) | gameplay-developer | fait | 479 tests verts ; 24 tests d'analyse, JSON déterministe ; D32 |
| L25 | Performance : normaliser `ranks` une seule fois (avant T10) | gameplay-developer | fait | 486 tests verts ; passage de 1 000 joueurs à logs pleins : 11,9 s → 5,3 s CPU, 25 M → 376 k appels |
| L18 | T16b : clés strictes dans `upsert_quality_daily` pour les deux stockages | gameplay-developer | fait | 404 tests verts sans base, 436 avec Postgres 16 ; liste de colonnes unique, vérifiée contre la migration |
| L23 | PR #1 vers `main` (Q9) | director | fait | fusionnée (`ed1bdf6`), CI verte (test + postgres) |
| L26 | PR #2 vers `main` (T11, L25) | director | fait | fusionnée (`63d1268`), CI verte sur la tête |
| L24 | T10 : premier passage réel (`probe.yml` lancé à la main) | director + humain | fait | 2e essai (run 43464546779) `ok` : 1 000/1 000 logs, 18 946 combats distincts, 112 s ; D33. 1er essai : run 43452787448 : `failed` / `missing_token`, le secret `CR_API_TOKEN` arrive vide dans le workflow. Le chemin d'échec a fonctionné (summary publié sur `j0-results`, code 1). En attente de l'humain |
| L27 | `BATTLELOG_CAPACITY = 30` (D33) | gameplay-developer | fait | 497 tests verts ; logs de 30 à 40 entrées comptés pleins |
| L28 | T12 : sonde horaire 48 h | cron-job.org → `workflow_dispatch` | fait (close à 24 h) | déclencheur externe validé le 2026-11-14 à 08:15 UTC (204, run #5) ; un passage par heure à la minute 17 ; fin prévue le 2026-11-16 vers 08:17 UTC. Jeton à grain fin limité au dépôt, expire le 2027-02-12 |
| L29 | Prérequis T15 : `job_finished_at` dans les stockages, `finish_job`, `deadline` de `run_fetch` | gameplay-developer | fait | 515 tests verts sans base, 555 avec Postgres 16 ; contrat d'interface respecté |
| L30 | T15 : pipeline de collecte MVP (`tracker.collect`) | gameplay-developer | fait | 545 tests verts, 30 tests de collecte (trou provoqué, garde de taille, échéance, non-fuite des secrets) ; D34 |
| L31 | T17 : rejeu depuis l'archive | gameplay-developer | fait | 564 tests verts ; rejeu sur base vide = mêmes tables, sur base remplie = 0 insertion ; D35 |
| L32 | Avant T20 : compteurs HTTP et conflits dans l'archive (D35 (2)), M22/M26 ignorent les rejeux (D35 (1)), corrections de `collect.yml` (D34), cocher T9–T17 dans TASKS | gameplay-developer + game-architect | fait | L32a `60cd693` et L32b `d564945` : 579 tests verts, 621 avec Postgres ; D40, D42 |
| L34 | `probe analyze` : passages cron-job.org traités comme planifiés (D41) | gameplay-developer | fait | `3c9ff6c`, 584 tests verts |
| L33 | Déduplication tolérante à ±2 s (D39, §9.3), calendrier (D45 (5)), `null` au rejeu, arrêt si créneau honoré | gameplay-developer | fait | `b38fc0c` : T22–T25 ; 632 tests verts, 679 avec Postgres ; D50 |
| L35 | Tour du studio : tableau de bord du projet (lots, décisions, roadmap, questions, journal) | director | fait | onglets Vue d'ensemble, Lots, Décisions, Roadmap, Questions, Journal ; `docs/studio/sync_tower.py` → collection `project` |
| L36 | T18 : spec v2 (D26–D44 ; dédup ±2 s, déclencheur externe, cadence 3 h et conservation 60 j provisoires) | game-designer | fait | `docs/GDD.md` v2.0 ; D45 |
| L37 | Report de la spec v2 : ARCHITECTURE (§7, §8.2), `tracker/config.py` à 3 h, clés M27 et `RETENTION_TARGET_RATIO`, tâches L33/M27 dans TASKS | game-architect | fait | `3541785`, `ef1d678`, `4ee358d` : 599 tests verts ; T22–T27 ajoutées ; saisons (D47, D49) ; D48 |
| L38 | Spec v2.1 : conservation d'une saison (35 j), archivage de saison renvoyé au jalon v0.2.1 (D46) | game-designer | fait | `docs/GDD.md` v2.1 : ≈ 44 % du quota au préliminaire, 57 % au scénario haut |
| L39 | Spec v2.2 : purge alignée sur les saisons (premier lundi du mois, 7 j de grâce) (D47) | game-designer | fait | `docs/GDD.md` v2.2 : pic 42 j = 52 % du quota (préliminaire), 67 % (scénario haut) |
| L40 | T27 : `probe analyze` aligné sur §8 v2 (avant l'analyse finale du 16/11) ; T26 : purge par saison (M27) | gameplay-developer | fait | `c37cecf`, `1d8642b` : 674 tests verts, 725 avec Postgres ; analyse réelle : J0-6, J0-9, J0-10 go |
| L41 | Enquête sur l'estimateur des combats manqués (J0-4) ; gel de `quality_daily` le jour du reset (D51) | gameplay-developer | fait | `dc10dab`, `bcdfb05` : cause trouvée (fenêtre M20 depuis `L`) ; 689 tests verts ; D52 |
| L42 | Spec v2.3 : M20 (fenêtre depuis le passage précédent), J0-4 (seuil sur M20, observés en repère), §8 intervalles réguliers, notes de L40 (D51 (2)) et L33 (D50 (3)) | game-designer | fait | `docs/GDD.md` v2.3 |
| L43 | Code : M20 selon D52 dans la collecte et l'analyse, verdict J0-4 sur la nouvelle estimation | gameplay-developer | fait | `628928a`, 691 tests verts ; J0-4 provisoire : 2 h passe, 3 h à 3,12 % |
| L44 | Spec du site v1 (méta des cartes, public) et des agrégats de cartes v0.2 : métriques, segments, tendances, signaux, pages | game-designer | fait | `docs/GDD.md` v2.4 §10 (M28–M42, pages S1–S5) ; D54 |
| L45 | Architecture du site v1 : stack, hébergement Vercel, lecture des données (Supabase ou snapshots), calcul des agrégats, maquette sur données J0 | game-architect | fait | `1768f42` : Astro statique + JSON (D55), `j0-aggregates.yml`, démo réelle ; T28–T37 |
| L46 | Spec v2.5 : winrate de référence par segment (D56), `sides_unranked`, Q16/Q17 | game-designer | fait | `docs/GDD.md` v2.5 : M43, M44 (référence stratifiée, 100 % du volume) |
| L47 | T28 migration et droits `anon`, T29 `analyze` (M28–M34), T30 `analyze --source j0` | gameplay-developer | fait | `d0e21f4` : 757 tests verts, 814 avec Postgres ; T30 attend le schéma T31 ; D57 |
| L48 | T32 référentiel `/cards`, T33 squelette du site Astro et CI | gameplay-developer (2) | fait | `1c818b9`, `5ce6ca5` : build vert, 41 tests vitest ; CI à vérifier après push |
| L49 | T31 : fenêtres, Wilson, référence et winrate relatif (M43, M44), signaux RISING/FALLING/ANOMALY, schéma définitif du snapshot ; finir T30 | gameplay-developer | fait | `97dfd44`, `f108ee9` : snapshot `card_snapshot/1`, 794 tests verts |
| L50 | T34 : site aligné sur `card_snapshot/1`, titre « CR Meta Tracker » (D58), courbes de la page carte S3, pages S1–S5 complètes | gameplay-developer (2) | fait | `e2edbe5`, `a02a994` : build vert, 59 tests vitest ; D59 |
| L51 | T37 (partie sans base) : vérification QA du site v1 sur fixtures | qa-tester | fait | `docs/qa/SITE_V1.md` : build, 59 tests vitest, Lighthouse accessibilité 100 ; 0 bloquant, 0 majeur, 8 mineurs (B1–B8), 9 écarts (E1–E9) tranchés en D63 ; recomptages sur données réelles à refaire après la fusion |
| L52 | T35 : workflow `site-data.yml` (écriture et tests, sans exécution) | gameplay-developer | fait (écriture) | `5903ae0` : 809 tests verts (57 Postgres sautés sans base), 8 tests du workflow ; exécution réelle sur GitHub à faire après T20 ; D61 |
| L53 | Spec v2.6 : revue J0 appliquée (2 h, grâce 3 j), §5.2 recalculé, règles dérivées de la cadence, gel avant purge (M41), reports D57, D59, D61 | game-designer | fait | `docs/GDD.md` v2.6 relue : plus aucune valeur [PROV], §4.7 et §5.2 recalculés (pic 322 Mo, 64,3 %), verdicts J0 finaux, garde de gel ajoutée ; Q25–Q28 tranchées en D65 |
| L54 | Config à 2 h et grâce 3 j, T21 retrait de la sonde, test « jours figés avant la purge » | game-architect | fait | `95df86b`, `257ec87`, `aa55ccc`, `31e8eab` (+ suppression de `probe.yml` dans `40984c2`) : 814 tests verts, 57 Postgres sautés (relancé par le director) ; gel avant purge vérifié sur le calendrier réel, 4 cas ; T21 cochée ; D66 |
| L55 | Site : bugs B1–B8, astro 7.4.12, build de production refusé sans `data/` (D63) | gameplay-developer | fait | `f0521e4`…`f693233` : 69 tests vitest verts, 0 vulnérabilité npm, build refusé sans `data/` (code 1, vérifié par le director) ; chaque bug testé et revu dans Chromium ; D64 |
| L56a | Spec v2.7 : Q25 (`runs_ok`), constantes J0, D63 (4), D64, textes du site | game-designer | fait | `docs/GDD.md` v2.7 relue : Q25 (`runs_degraded_m20`), `J0_MAX_GAP_H`, arrondi, textes exacts du site, Vie privée ; Q18, Q19, Q25–Q28 fermées ; Q29, Q30 tranchées en D68 |
| L56b | Site conforme à la spec : cadence lue dans le snapshot, « non certifiés », fenêtre incomplète sur S1, historique de S1, fixtures à 2 h | gameplay-developer | fait | `303f8c8`…`e9ccbec` : 77 tests vitest verts (relancés par le director), builds collecte et J0 verts, 29 contrôles Chromium ; aucun « 3 h » ni « 48 h » ; D67 |
| L57 | Garde de gel (M27, D65 (1)), puis règle Q25 de `runs_ok` dès la spec v2.7 ; docstrings à 2 h | gameplay-developer | fait | `5ffda84`, `cf8e6d1`, `cdc7585`, `91d0e93` : 861 tests verts sans base (relancés par le director), 932 avec Postgres 16 (agent) ; garde de gel testée sur les deux stockages, cas (a)–(d) et analyse absente 3 jours ; migration `20261115000000` ; D70 |
| L58 | Site : derniers écarts à la spec v2.7 (limite « niveau des cartes, archétypes », S4 sans cadence, Vie privée et icônes, `referrerpolicy`) | gameplay-developer | fait | `853a0b2`, `08878b8` : 83 tests vitest verts (relancés par le director), 35 contrôles Chromium ; textes comparés à la spec par les tests ; aucun écart connu avec la v2.7 |
| L59a | Spec v2.8 : rattrapage du jour du reset (M41, M27), purge pendant un report, levée de la garde, chiffres des exemples A, C, F ; Q29, Q30 fermées | game-designer | fait | `docs/GDD.md` v2.8 relue : M41 (4) rattrapage, M27 purge à `C` pendant un report et levée de la garde, exemples recalculés (1,83 / 4,80 / 6,44 %), critères (a)–(f) ; textes du site inchangés |
| L59b | ARCHITECTURE, TASKS, README : `season_cutoff`, 3e migration, colonne `runs_degraded_m20`, D61 (1), D64 (3), T35 | game-architect | fait | `59b7c59`, `efbc3bb`, `ccfa8db` : 861 tests verts sans base, 932 avec Postgres 16 (agent) ; migration 20261115 relue et testée ; procédure de rejeu (§11.8) ; actions humaines ordonnées (§11.9) ; D72 |
| L60 | Design system du site v1 : thème sombre bleu nuit/roi, accent jaune orangé, lecture de statistiques et tableaux de bord ; tokens, composants, application au site (style seulement) | ui-designer | fait | `6b8b0a0` : `docs/DESIGN_SYSTEM.md` v1.0, `site/src/ui/` (tokens, composants, contrôle des contrastes : 74 paires conformes) ; 83 tests vitest verts (relancés par le director), build et `check:dist` verts, axe-core sans violation ; captures `docs/design/screens/` ; écarts GDD : aucun |
| L61 | QA du design system : conformité DESIGN_SYSTEM et M38, Lighthouse, 360/1280 px | qa-tester | fait | `c9d7d51`, `docs/qa/DESIGN_SYSTEM_V1.md` : Lighthouse 100 sur 14 vues, axe 0 violation, M38 conforme ; 1 majeur (B10), 4 mineurs (B12–B15), E10, U1–U5 ; tranchés en D81 |
| L67 | Design system v1.2 : B10, B12, B13, B14, B15 (favicon), E10, U1–U5, accent/avertissement trop proches (R) | ui-designer | fait | `158b249` : DESIGN_SYSTEM v1.2 ; 106 tests, build, `check:dist`, contrastes (170 paires) verts, relancés par le director ; axe 0 violation (28 analyses) ; B10, B12–B15, E10, U1–U5, R corrigés et mesurés |
| L69 | QA finale des deux thèmes (v1.2) avant l'ouverture du 19/11 | qa-tester | fait | `2b1f5a2`, `docs/qa/DESIGN_SYSTEM_V1_2.md` : **GO** ; Lighthouse 100 sur 28 rapports, axe 0 violation sur 56, M38 et M45 conformes, tous les re-tests passent ; B16 mineur ; B10 vérifié dans Chromium seulement ; D84 |
| L70 | R5 : espace insécable dans « n = … » (S1, `SignalList.astro`) | gameplay-developer | fait | `fb1ae11`, `063ca69` : `nEquals`, 0 « n = » à espaces normales dans `dist/` (2 607 insécables) ; 124 tests vitest verts (relancés par le director), build et `check:dist` verts |
| L71 | PR #5 vers `main` (design system v1.2, spec v2.9) | director | fait | fusionnée (`f8c3200`) avec l'accord de l'humain, CI verte (test, postgres, site, Vercel) ; D85 |
| L72 | Fixture du site avec les vrais liens d'icônes de l'API (prévisualisation réaliste) | gameplay-developer | fait | `7be8cd4` : 23 vrais liens (archive `archive-2026-11`, run 2) + Tornado à `null` ; `card-icons.json` versionné ; 129 tests, build, `check:dist` verts ; chargement réel non vérifiable ici (proxy), à confirmer en prévisualisation Vercel |
| L73 | Repli d'icône de carte (image absente ou en échec) aux couleurs du thème | ui-designer | fait | `62b2845` : DESIGN_SYSTEM v1.3, repli d'icône (chargée / absente / en échec) ; 129 tests, build, `check:dist`, contrastes (86 paires par thème) verts, relancés par le director ; 16 vues Playwright sans image cassée ni décalage, axe 0 violation ; limite : sans JavaScript, Chromium dessine son pictogramme d'image cassée |
| L74 | PR #6 vers `main` (icônes, repli, design system v1.3) | director | fait | fusionnée (`332fc33`) avec l'accord de l'humain, CI verte (test, postgres, site, Vercel) ; D87 |
| L75 | Spec : besoins utilisateur `J…` du site (v2.10) | game-designer | fait | `docs/GDD.md` v2.10 relue : J1–J15 (+ J16–J23 futurs), pages → besoins, Q32–Q34 ; aucun texte exact ni règle changés |
| L76 | Revue du parcours utilisateur : `docs/design/PARCOURS.md`, audit S1–S5, propositions et maquettes (sans code) | ui-designer | fait | `0041729` : `docs/design/PARCOURS.md` v1 (PA1–PA14 mesurées à 360 et 1280 px), audit A1–A12, propositions R1–R11, 5 maquettes et captures ; DESIGN_SYSTEM v1.4 (doc) ; aucun code du site modifié ; D94 |
| L77 | Refonte allégée de l'accueil S1 : 3 variantes maquettées, comparées en charge et en étapes | ui-designer | fait | `c0da73e` : variantes A, B, C (+ jour d'ouverture), mesures : 355 → 197 / 76 / 44 nombres, 6,8 → 5,0 / 2,7 / 2,0 écrans à 360 px ; recommandation C, repli B ; Q37 |
| L78 | Spec v2.11 : nouvel accueil C, R1, R2, R3 (S3), R5, R6, R8, M39 sur S1, `signal_readiness`, `ANALYZE_TIME_UTC` | game-designer | fait | `docs/GDD.md` v2.11 relue : M46 `signal_readiness`, M47 accueil C, M48 recherche `q`, R1/R3/R7/R8, M38–M42 ajustées, critères v2.11 ; Q38, Q39 tranchées en D98 |
| L79 | Code : analyze (snapshot) + site (S1 variante C, S2 recherche, S3 R3/R8) | gameplay-developer | à faire (après L78, après l'ouverture) | D96 |
| L80 | R9–R11 (CSS/tokens) + composants du nouvel accueil | ui-designer | à faire (après l'ouverture) | D94, D96 |
| L81 | Étude decks (v0.3/v0.4) : besoins, métriques, archétypes, constitution, seuils — `docs/etudes/DECKS.md` | game-designer | fait (v1, volumes à compléter avec L82) | `docs/etudes/DECKS.md` : besoins J17/J18 + J24–J31, règles candidates DK1–DK12, archétype = pivot à ≤ 2 cartes d'écart, garde-fous joueurs distincts et vie privée, découpe v0.3-0 → v0.4, Q40–Q50 |
| L82 | Étude decks, faisabilité technique et mesures sur données réelles — `docs/etudes/DECKS_TECHNIQUE.md` | game-architect | en cours | D97 |
| L83 | Étude decks, impact sur le parcours et le site (pages, navigation, maquettes) | ui-designer | à faire (après L81, L82) | D97 |
| L68 | Dépendances du site : 13 vulnérabilités « high » (`picomatch`) | gameplay-developer | fait (sans changement) | aucune version corrigée de picomatch (≤ 4.0.7 = dernière publiée) ; 106 tests, build, `check:dist` verts ; risque accepté en D82 |
| L62 | Marges des courbes S3 (`CHART` de `config.ts`) : étiquettes d'axe lisibles à 360 px (B9) | gameplay-developer | fait | `1ff94d6` : 91 tests vitest verts (relancés par le director), build et `check:dist` verts ; 360 px : étiquettes 9,3 → 12,4 px, 0 chevauchement sur les 48 pages carte (360 et 1280) ; taille au bureau à réduire par les tokens (D78) |
| L63 | Thème clair + bouton de bascule (D77) : tokens du thème clair, contrastes, bouton dans l'en-tête, préférence mémorisée | ui-designer | fait | `77e2de3` : DESIGN_SYSTEM v1.1 ; 106 tests vitest, build, `check:dist` (stockage compris) et contrastes des deux thèmes (158 paires) verts, relancés par le director ; axe-core 0 violation (20 analyses) ; étiquettes des courbes 17 px à 1280 ; D80 |
| L66 | Spec v2.9 : M45 « sombre si préférence sombre ou indisponible », ordre clavier de l'en-tête (D80) | game-designer | fait | `docs/GDD.md` v2.9 (complément 2) relu : thème initial et ordre clavier ; aucun texte visible changé |
| L64 | Spec : bascule de thème dans §10 (textes, comportement, critères) | game-designer | fait | `docs/GDD.md` v2.9 relue : M45, texte S5, critères §10.9 ; D79 |
| L65 | Texte S5 « Vie privée » (M45), constantes `SITE_THEME_*`, tests « stockage » ajustés, B11 (`SeriesChart` lit `CHART.axis`) | gameplay-developer | fait | `128a5c8` : texte S5 (`PRIVACY_THEME_NOTICE`), constantes `SITE_THEME_*`, contrôle « stockage limité à `theme` après clic » dans `check:dist`, B11 testé ; 96 tests vitest et `check:dist` verts sur HEAD + lot (agent) |

## Prochaines étapes
1. **Ouverture du site public (2026-11-19)** : si le 18/11 est valide dans `quality_daily`, l'humain pose `SITE_DATA_ENABLED = true` et active le job cron-job.org de 03:50 UTC ; le director lance la première exécution de `site-data.yml`.
2. **Nouvel accueil (variante C, D96)** : spec v2.11 (L78), puis code (L79, L80) et QA, après l'ouverture ; PR vers `main` avec l'accord de l'humain.
3. **Étude decks (D97)** : L82 (technique, en cours), L81 (besoins et métriques), L83 (parcours et maquettes) ; puis ajustement de la roadmap v0.3/v0.4.
4. **Jalon MVP** : 7 jours consécutifs valides, vérifiés par le QA ; Q14 à trancher avant le 2026-12-10.
5. **Après l'ouverture** : B16 et remarques d'ergonomie (D84) dans L80 ; surveiller picomatch (D82).

## En attente de l'humain
- Vercel (D91, remplace D88) : Ignored Build Step = `git diff --quiet "$VERCEL_GIT_PREVIOUS_SHA" HEAD -- . ../data 2>/dev/null && exit 0 || exit 1`, puis redéployer la branche et `main`.
- Après la fusion sur `main` : créer le job cron-job.org de la collecte en `17 */2 * * *` (UTC), corps `{"ref":"main","inputs":{"trigger":"schedule"}}` (D40).
- Vercel : **ne pas cliquer Import** avant la fusion ; à l'import, nom de projet `cr-meta-tracker` (D58), Root Directory `site`, preset Astro.
- Q14 : classements gardés 7 jours ? (hypothèse par défaut : non pour l'instant, à décider sur mesures avant le 2026-12-10).
- Ne plus lancer de lots depuis l'ancienne session (D60).
- Renouveler le jeton cron-job.org avant le 2027-02-12.
