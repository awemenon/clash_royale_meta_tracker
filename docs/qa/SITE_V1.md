# QA — Site v1 « CR Meta Tracker » (lot L51, tâche T37, partie vérifiable sans base)

- Date : 2026-11-15 · commit testé : `dfa6b9a` · spec : GDD v2.5 §10 · ARCHITECTURE §11.
- Données utilisées : **fixtures synthétiques** de `site/test/fixtures/` (pas de dossier `data/` dans le dépôt).
  - build par défaut (`collect`, snapshot `2026-11-20`, 3 snapshots datés, séries `2026-10` et `2026-11`) ;
  - build J0 (`SITE_DATA_DIR=test/fixtures/j0`, snapshot `2026-11-13`) ;
  - 5 variantes fabriquées par le QA hors dépôt (copies de la fixture `collect` modifiées : `day_valid=false`
    avec et sans signaux, `computed_at` = maintenant − 31 h / − 29 h, `computed_at=null`), construites avec
    `astro build --outDir` vers un dossier temporaire.
- Outils : Node 22.23.4, Playwright (Chromium 1243), Lighthouse 13.6.0, axe-core (installés hors dépôt).
- Scripts du QA (rejouables) : `docs/qa/site_v1/scripts/` ; captures : `docs/qa/site_v1/`.
- Rien n'a été modifié dans `site/`, les tests, le code ou le GDD. Serveur local arrêté en fin de session.

## 1. Résumé

**Site utilisable : oui** (sur fixtures). Les 52 pages du build `collect` et les 28 pages du build J0 se
chargent sans erreur console. Aucun bug bloquant ni majeur. 8 bugs mineurs (B1–B8), 9 écarts au GDD
constatés (E1–E9), dont aucun ne touche un chiffre affiché.

- Critères « Site v1 » de §10.9 : **9 conformes**, **1 conforme avec réserve** (traçabilité : arrondi au
  demi-dixième, B2), **1 non vérifiable maintenant** (clé anonyme Supabase).
- Contrôles sur données réelles (recomptage 3 × 3, invariants, calibration J0) : **non faits**, voir §7.
- **Tout ce qui suit vaut pour des données synthétiques.** Le rendu des vraies icônes, les volumes réels et
  les cas absents des fixtures (§7) restent à contrôler sur les données J0.

## 2. Installation, build, tests

| Commande (dans `site/`) | Résultat exact |
|---|---|
| `npm ci` | `added 289 packages, and audited 290 packages in 6s` · `1 moderate severity vulnerability` (voir R1) |
| `npm run build` (`astro check && astro build`) | code 0 · `Result (46 files): 0 errors, 0 warnings, 0 hints` · `52 page(s) built in 1.18s` |
| `npm test` (`vitest run`) | code 0 · `Test Files 11 passed (11)` · `Tests 59 passed (59)` |
| `npm run check:dist` | code 0 · `dist/ : 52 pages contrôlées, aucun tag, mention Supercell partout` |
| build J0 (`SITE_DATA_DIR=test/fixtures/j0`) | code 0 · `28 page(s) built` |
| `python3 -m pytest` | **non exécuté** : `No module named pytest` dans cet environnement (hors périmètre du lot) |
| Validation des 7 JSON de fixture contre `docs/snapshot.schema.json` (jsonschema, script QA) | 7 / 7 conformes |

## 3. Critères d'acceptation « Site v1 » (GDD §10.9)

| # | Critère | Verdict | Preuve |
|---|---|---|---|
| 1 | Chaque page S1–S5 affiche le bloc de fraîcheur (M42) et le texte S5 mot pour mot en pied de page | **Conforme** (réserve E1 sur le libellé de la source) | `scripts/t1.js` : 52 + 28 pages parcourues par les liens ; sur chacune, pied de page = les deux phrases du GDD (comparaison de chaîne exacte après normalisation des espaces) et bloc « Données jusqu'au … 23:59 UTC · calculées le … UTC · dernière collecte … UTC · source : … ». 0 échec. Captures `s1…s5_*.png`. |
| 2 | Bandeau « Données en retard » à 31 h, pas à 29 h ; `day_valid = false` → bandeau de jour incomplet et aucun signal | **Conforme** | `scripts/t2.js`. Même `dist/`, horloge du navigateur avancée (sans rebuild), sur les 5 types de page : −1 h, 29 h, 30 h pile → masqué ; 30 h + 1 s, 31 h, 10 jours → affiché. Confirmé à l'horloge réelle par deux builds (`computed_at` = maintenant − 31 h : affiché ; − 29 h : masqué). Variante `day_valid=false`, `signals=[]` : bandeau « Jour 20/11/2026 incomplet : gap_too_long ; coverage_low » sur les 5 pages, 0 ligne de signal sur S1, colonne « Signal du jour » de S2 vide. Captures `s1_retard_31h_360.png`, `s1_29h_360.png`, `s1_retard_31h_bureau.png`, `s1_jour_invalide_bureau.png`. Voir B6 (snapshot non conforme) et E8. |
| 3 | Traçabilité (P2) : 20 nombres retrouvés à l'identique | **Conforme avec réserve** | §5 : 20 / 20 retrouvés. Contrôle étendu : 3 105 cellules de S2 (15 vues), 6 210 cellules des tableaux S3 et 13 662 cellules des tableaux par jour comparées au snapshot et aux séries avec une mise en forme réécrite par le QA : 5 valeurs distinctes diffèrent d'un dixième, toutes sur un demi-dixième exact (B2). |
| 4 | Aucun tag de joueur dans le HTML ni les données servies | **Conforme** (sur fixtures) | `grep -rEo '#[0289PYLQGRJCUV]{3,}'` : 0 résultat sur les 55 fichiers de `dist/` (HTML, JS, CSS, `data/snapshot.json`) et les 31 du build J0 ; 0 aussi sans tenir compte de la casse. Clés du JSON servi : aucune clé de joueur (`name` = nom de carte). À refaire sur le `dist/` des données réelles. |
| 5 | Clé anonyme : lecture refusée sur les tables brutes, permise sur les agrégats, écriture refusée | **Non vérifiable maintenant** | Pas de base Supabase accessible. Le site lui-même n'embarque aucune clé et ne contacte pas Supabase (requêtes observées : §4.3). |
| 6 | S2 : tri croissant et décroissant sur chaque colonne, vides en fin ; segment/fenêtre → URL ; rechargement → même vue | **Conforme** | `scripts/t3.js` : 11 colonnes × 2 sens × 5 vues (Top 100 1 j, Top 100 7 j, Top 1000 1 j, Top 1000 7 j, Top 500 saison) = 110 tris ; ordre vérifié sur les valeurs brutes du snapshot (sauf colonne « Signal du jour » : seule la position des vides est vérifiée) ; aucune valeur vide avant une valeur pleine. `aria-sort` et URL (`&sort=…&order=…`) à jour à chaque clic. 15 combinaisons segment × fenêtre : URL correcte. 20 URL rechargées dans un nouvel onglet : lignes, en-tête, sélecteurs et tri identiques. Exemple : `/cartes?segment=100&sort=wr_rel&order=asc` → 11 écarts croissants puis 10 « — ». Capture `s2_tri_wr_rel_asc_top100_7j_bureau.png`. |
| 7 | S1 : liste sans signal → texte prévu ; carte sans signal : ni flèche ni couleur | **Conforme** | Build J0 et variante jour invalide : 3 × « Aucun signal au-dessus des seuils aujourd'hui » (`j0_s1_*.png`). Audit `scripts/t5.js` : les caractères ▲ ▼ ◆ → n'apparaissent que dans les blocs de signaux, la colonne « Signal du jour » et l'historique des signaux ; « monte »/« chute » seulement dans les titres de listes et les définitions de S4. Couleurs de texte de tout le site : 3 (texte, texte atténué, lien). Voir E7 (flèches de tri). |
| 8 | S3 : aucun point d'écart sous `WINRATE_MIN_GAMES` ; aucun point 7 j pour une fenêtre incomplète | **Conforme** | `scripts/t4.js` : 288 courbes (24 cartes × 3 segments × 2 saisons × 2 courbes). Écart : 1 518 points tracés, tous avec `games_wr ≥ 100` et jour valide ; 0 point sur les 711 jours-cartes sous le seuil ; ligne et bande ne passent par aucun jour non affichable. Usage 7 j : 1 518 sommets, tous sur une fenêtre complète selon un calcul M35 refait par le QA (7 jours dans la saison, `decks > 0`, ≤ 1 jour invalide) ; 0 sommet les 6 premiers jours d'une saison. Captures `s3_courbes_*.png`. |
| 9 | S4 : seuils affichés égaux à ceux du snapshot | **Conforme** | 40 / 40 clés de `thresholds` affichées à l'identique (`td[data-threshold]`), aucune en trop. Valeurs reprises dans le texte (10, 200, 100, 400, 1.96, 400…) cohérentes. Par ailleurs : 36 clés de §10 comparées GDD ↔ `tracker/config.py` ↔ fixture : aucune différence de valeur ; `analyze.thresholds()` et la fixture ont les mêmes 40 clés. |
| 10 | Écart en premier (D56) | **Conforme** | S1 (signaux et top cartes), S2, S3 (fenêtres, tableau par jour, historique) : la colonne ou le texte « Écart à la référence » précède toujours « Winrate brut », avec intervalle ; winrate brut jamais seul (masqué en même temps que l'écart sous 100 parties) ; écart sans couleur (mêmes 3 couleurs de texte que le reste, aucun fond) ; S2 affiche `ref_wr` + intervalle + n et `unranked_share` en en-tête (15 vues comparées au snapshot), avec lien vers S4 ; `?sort=wr_rel` fonctionne (défaut décroissant) ; courbe (b) : une ligne 0 par courbe, points positifs au-dessus, négatifs en dessous ; S4 contient « Pourquoi un écart à la référence » avec référence et part hors segment lues dans le snapshot. Mentions « faible confiance » (100 ≤ n < 400) et « référence globale » (`ref_stratified=false`) présentes exactement où attendu. |
| 11 | Aucune publicité, aucun traceur tiers, aucun formulaire de compte | **Conforme** (voir E4) | §4.3 : 0 cookie, 0 `localStorage`, 0 formulaire, 0 iframe, 1 seul script (local), 1 feuille de style (locale). Seul hôte externe contacté : `api-assets.clashroyale.com` pour les icônes (images). |
| J0 | Le site tourne sur les données J0 avec le bandeau J0 et S1–S5 ; S1 affiche « Aucun signal » | **Conforme sur la fixture J0 ; non vérifiable sur données réelles** | Build J0 : 28 pages, bandeau permanent, pas de bandeau de retard même à +10 jours, 3 listes vides avec texte. Voir E2, E3. |

## 4. Détail des contrôles

### 4.1 Fraîcheur (M42) — bandeau calculé dans le navigateur (demande du coordinateur)

- Le bandeau « Données en retard » est rendu dans le HTML avec l'attribut `hidden`, puis **affiché par un
  script dans le navigateur** à partir de `Date.now()`, de `data-computed-at` et de `data-stale-after-h`
  (valeur lue dans le snapshot : 30).
- Preuve : un seul `dist/` (build du 15/11, `computed_at = 2026-11-21T03:52:00Z`), horloge Playwright
  réglée sans rebuild :

  | Âge de `computed_at` | Bandeau (S1, S2, S3, S4, S5) |
  |---|---|
  | −1 h (avant le calcul) | masqué |
  | 29 h | masqué |
  | 30 h pile | masqué (règle « > 30 h ») |
  | 30 h + 1 s | affiché |
  | 31 h | affiché |
  | 10 jours | affiché |

- Conséquence pour L52 / D61 : un site dont les données n'arrivent plus affiche bien le retard sans
  nouveau déploiement. **Conforme à M42.**
- Limites constatées :
  - **sans JavaScript**, le bandeau n'apparaît jamais (build − 31 h, JS coupé : bandeau `hidden`, la date de
    calcul reste lisible). C'est le comportement décrit par ARCHITECTURE §11.2 ;
  - `computed_at = null` (permis par le schéma) : « calculées le — » et jamais de bandeau (B7).

### 4.2 Tableau S2

- Vue par défaut : Top 1000, 7 j, usage décroissant, URL `/cartes` sans paramètre.
- L'URL ne porte que les valeurs différentes du défaut (`/cartes?segment=100&window=3`). L'exemple du GDD
  `?segment=100&window=7` est accepté.
- Paramètres invalides (`?segment=42&window=99&sort=foo&order=up`, `?signal=rising`) : vue par défaut,
  sans erreur ; l'URL invalide reste dans la barre d'adresse.
- Tri au clavier (Entrée sur l'en-tête) : fonctionne, focus conservé, contour de 3 px.

### 4.3 Requêtes réseau, traceurs

Relevé Playwright sur toutes les pages des deux builds (`scripts/t1.js`) :

| Type | Cible |
|---|---|
| document | pages locales |
| stylesheet | `/_astro/Layout.*.css` (local) |
| script | `/_astro/index.astro_astro_type_script_index_0_lang.*.js` (local, 8,7 Ko) |
| fetch | `/data/snapshot.json` (local, S2 seulement, 263 Ko) |
| image | `https://api-assets.clashroyale.com/cards/300/…` (**externe**, icônes ; URL factices dans les fixtures) |

Recherche dans `dist/` de `google-analytics|gtag|googletagmanager|plausible|matomo|facebook|hotjar|sentry|adsbygoogle|doubleclick|sendBeacon` : 0 résultat. Autre domaine cité : `www.supercell.com` (lien du pied de page, pas une requête).

### 4.4 Lisibilité à 360 px et bureau

Mesures `scripts/t7.js` à 360 × 740, 320 × 640 et 1280 × 900, sur S1–S5 et le build J0 :

- aucun défilement horizontal de la page (largeur du document = largeur de l'écran) à 320, 360 et 1280 px ;
  aucun élément hors écran en dehors des tableaux défilants ; passage 1280 → 360 à chaud : correct ;
- aucun texte HTML sous 12 px ; les étiquettes des courbes SVG (11 unités dans un repère de 400) font
  ≈ 9 px à 360 px de large (R4) ;
- S2 à 360 px : première colonne figée (165 px sur 326 visibles), tableau de 1 340 px de large : une à deux
  colonnes de chiffres visibles à la fois (R3) ;
- captures : `s1_360.png`, `s2_360.png`, `s3_360.png`, `s4_360.png`, `s5_360.png`, équivalents `_bureau`,
  `j0_s1/s2/s3_*`, `s2_top100_1j_*` (vue « volume insuffisant »), `s3_saison_2026-10_*`.

### 4.5 Accessibilité

- **Lighthouse 13.6.0, mobile, catégorie accessibilité** (Chrome `/opt/pw-browsers/chromium`,
  `--headless=new --no-sandbox`, émulation mobile par défaut de Lighthouse : 412 px) :

  | Page | Score | Audits en échec |
  |---|---|---|
  | S1 `/` | 100 | aucun |
  | S2 `/cartes` | 100 | aucun |
  | S2 `/cartes?segment=100&window=1` | 100 | aucun |
  | S3 `/cartes/26000021` | 100 | aucun |
  | S4 `/methode` | 100 | aucun |
  | S5 `/mentions` | 100 | aucun |
  | J0 : S1, S2, S3 | 100 | aucun |

  Objectif ≥ 95 sur S1, S2, S3 : **atteint**.
- **axe-core à 360 px** (règles WCAG 2.0/2.1/2.2 A et AA + bonnes pratiques), 11 pages : aucune violation
  critique ou sérieuse. Deux règles signalées (B8) : `landmark-unique` (modéré, S3) et
  `image-redundant-alt` (mineur, S1 et S2). Contraste : classé « à vérifier à la main » par axe (texte sur
  fond non déterminé) ; Lighthouse ne relève aucun défaut de contraste.
- Contrôle manuel : `lang="fr"`, un seul `h1` par page, lien d'évitement, focus visible, `aria-sort` sur les
  en-têtes, SVG avec `role="img"`, titre, description et tableau équivalent dans un `<details>`.

## 5. Traçabilité : 20 nombres du site retrouvés dans le snapshot

Tirage pseudo-aléatoire reproductible (`scripts/t6.js`, graine 20261115) sur le build par défaut
(snapshot `site/test/fixtures/collect/snapshots/2026-11-20.json`, servi à l'identique dans
`dist/data/snapshot.json`). Dans la colonne « site », le signe moins typographique est transcrit « - ».
Verdict : **20 / 20 concordent** (fraction × 100, arrondi à 1 décimale ; « — » quand `display` vaut `hidden`).

| # | Page | Carte | Champ du snapshot | Valeur site | Valeur snapshot | Marque M38 |
|---|---|---|---|---|---|---|
| 1 | S2 /cartes?segment=100&window=7 | Mini P.E.K.K.A | segments.100.windows.7.cards[26000018].evo_share | 0,0 % | 0 | display: usage=shown, winrate=hidden |
| 2 | S2 /cartes?segment=100&window=14 | Archers | segments.100.windows.14.cards[26000001].appearances | 761 | 761 | display: usage=shown, winrate=shown |
| 3 | S2 /cartes?segment=500&window=season | Balloon | segments.500.windows.season.cards[26000006].mirror_rate | 6,8 % | 0.068215 | display: usage=shown, winrate=shown |
| 4 | S2 /cartes?segment=1000&window=14 | Skeleton Army | segments.1000.windows.14.cards[26000012].wr_rel (+ _ci) | -2,6 pt [-3,6 ; -1,5] | [-0.025906,[-0.036368,-0.015484]] | display: usage=shown, winrate=shown |
| 5 | S2 /cartes?segment=500&window=season | The Log | segments.500.windows.season.cards[28000011].hero_share | 0,0 % | 0 | display: usage=shown, winrate=shown |
| 6 | S2 /cartes?segment=500&window=season | Fireball | segments.500.windows.season.cards[28000000].winrate (+ _ci) | 58,7 % [57,0 – 60,4] | [0.587134,[0.570272,0.603794]] | display: usage=shown, winrate=shown |
| 7 | S2 /cartes?segment=100&window=3 | Goblin Barrel | segments.100.windows.3.cards[28000004].winrate (+ _ci) | — n = 33 | [0.666667,[0.496076,0.8025]] | display: usage=shown, winrate=hidden |
| 8 | S2 /cartes?segment=1000&window=1 | Skeleton Army | segments.1000.windows.1.cards[26000012].evo_share | 0,0 % | 0 | display: usage=shown, winrate=shown |
| 9 | S3 /cartes/26000006 (Top 500, 7) | Balloon | segments.500.windows.7.cards[26000006].wr_rel_delta | -0,3 pt | -0.00333 | display: usage=shown, winrate=shown, winrate_in=shown |
| 10 | S3 /cartes/26000004 (Top 100, 14) | P.E.K.K.A | segments.100.windows.14.cards[26000004].delta | — | null | display: usage=shown, winrate=low_confidence, winrate_in=hidden |
| 11 | S3 /cartes/26000012 (Top 100, 3) | Skeleton Army | segments.100.windows.3.cards[26000012].wr_rel | — n = 46 | [-0.013819,[-0.157383,0.116341]] | display: usage=shown, winrate=hidden, winrate_in=hidden |
| 12 | S3 /cartes/26000012 (Top 500, 1) | Skeleton Army | segments.500.windows.1.cards[26000012].ref_c | 58,4 % | 0.583762 | display: usage=shown, winrate=low_confidence, winrate_in=hidden |
| 13 | S3 /cartes/26000006 (Top 1000, season) | Balloon | segments.1000.windows.season.cards[26000006].winrate_in | 53,9 % [52,7 – 55,0] | [0.538586,[0.52671,0.550419],"g_in=6790"] | display: usage=shown, winrate=shown, winrate_in=shown |
| 14 | S3 /cartes/28000000 (Top 1000, 14) | Fireball | segments.1000.windows.14.cards[28000000].winrate | 56,7 % [55,4 – 58,0] | [0.567377,[0.554284,0.580377]] | display: usage=shown, winrate=shown, winrate_in=shown |
| 15 | S3 /cartes/26000006 (Top 1000, season) | Balloon | segments.1000.windows.season.cards[26000006].winrate | 61,1 % [60,3 – 61,8] | [0.610591,[0.603232,0.6179]] | display: usage=shown, winrate=shown, winrate_in=shown |
| 16 | S1 / (signal RISING) | Goblin Barrel | signals[RISING, 1000, 3 j].u0, u1, delta, a1, n1 | Top 1000 · 3 j · 5,3 % → 6,9 % · +1,7 pt · n = 1 589 / 22 871 | [0.052723,0.069477,0.016754,1589,22871] |  |
| 17 | S1 / (signal RISING) | Tornado | signals[RISING, 500, 3 j].wr_rel (+ _ci), winrate (+ _ci) | Écart à la référence : -1,2 pt [-4,9 ; +2,5] · winrate brut : 57,2 % [53,5 – 60,9] | [-0.011616,[-0.049216,0.025166],0.572485,[0.534885,0.609266],"games_wr=676"] |  |
| 18 | S1 / (top cartes, Top 500, 7 j, rang 4) | Giant | segments.500.windows.7.cards[26000003].winrate (+ _ci) | 58,2 % [56,7 – 59,6] | [0.581637,[0.566868,0.596262]] | display: winrate=shown |
| 19 | S1 / (top cartes, Top 500, 7 j, rang 7) | Balloon | segments.500.windows.7.cards[26000006].wr_rel (+ _ci) | +2,8 pt [+1,1 ; +4,6] | [0.028213,[0.010573,0.045564]] | display: winrate=shown |
| 20 | S1 / (référence, Top 1000, 7 j) | (segment) | segments.1000.windows.7.reference.ref_wr, ref_wr_ci, ref_wr_n ; totals.unranked_share | Référence du segment : 57,2 % [56,8 – 57,6] (n = 52 163) · 60,0 % des decks face à un adversaire hors segment | [0.572034,[0.567783,0.576274],52163,0.599985] |  |

Lignes 7 et 11 : la valeur existe dans le snapshot mais le site affiche « — n = … » parce que
`games_wr < WINRATE_MIN_GAMES` (33 et 46) : comportement attendu par M38. Ligne 10 : `delta` vaut `null`
(fenêtre précédente de 14 j hors saison), le site affiche « — ».

## 6. Conformité au GDD (v2.5, §10)

Le QA constate, il ne tranche pas.

| Mécanique | Attendu (GDD v2.5) | Constaté | Conforme |
|---|---|---|---|
| M42 bloc de fraîcheur | « … · source : collecte (Top 1000, toutes les 3 h) ou sonde J0 » | « source : collecte (Top 1000) » ; « , non certifiée » ajouté si `certified=false` | ❌ **E1** |
| M42 bandeau J0 | « Données de démonstration : sonde de faisabilité du … au … (48 h), pas de tendance calculable », à la place du bandeau de retard | « Données de démonstration : sonde de faisabilité du 12/11/2026 00:00 UTC au 14/11/2026 13:17 UTC ; jours exploitables : 12/11/2026, 13/11/2026 ; pas de tendance calculable ». Pas de « (48 h) », liste des jours ajoutée. Remplace bien le bandeau de retard | ❌ **E2** (libellé) |
| M41 mode J0 | Jours exploitables « marqués non certifiés » | En mode J0, la source affichée est « sonde J0 », sans le mot « non certifié » (la fixture J0 a `certified=false`) | ❌ **E3** |
| M42 retard | Bandeau si `now − computed_at > 30 h` | Calculé dans le navigateur, bascule entre 30 h et 30 h + 1 s, sur toutes les pages (§4.1) | ✅ (**E8** : jamais affiché sans JavaScript, prévu par ARCHITECTURE §11.2) |
| M42 jour invalide | Bandeau « Jour D incomplet » avec `reasons` ; aucun signal | Bandeau présent sur toutes les pages, raisons affichées telles quelles ; aucun signal si le snapshot n'en contient pas | ✅ (voir B6) |
| M38 seuils d'affichage | Usage « volume insuffisant (n = …) » sous 200 decks ; winrate « — » avec n sous 100 ; « faible confiance » de 100 à 399 | Vérifié sur les 15 vues de S2 et les tableaux S1/S3 à partir des effectifs bruts (pas du champ `display`) : aucun écart | ✅ |
| M38 / D56 écart en premier | Écart avant le winrate brut, avec intervalle, sans couleur ; « référence globale » si `ref_stratified=false` | Conforme sur S1, S2, S3 (critère 10) | ✅ |
| M38 / P3 tendance | Aucune flèche, couleur ni mot de tendance hors signaux | Aucun dans le contenu. Les en-têtes triables de S2 portent ↕ ↑ ↓ (indicateur de tri, en CSS), y compris sur la colonne « Delta » | ⚠️ **E7** (flèches de tri, pas de tendance : à trancher) |
| M39 affichage des signaux | 7 j sinon 3 j ; types opposés → les deux, « contradictoires » ; badge « Top 100 d'abord » | 7 j sinon 3 j : vérifié (colonne S2). Badge : conforme à `top100_lead`. « contradictoires » : **cas absent des fixtures**, non vérifié dans le navigateur | ✅ / non vérifié |
| S1 | 3 listes triées par \|z\| décroissant, limitées à `SITE_SIGNALS_MAX`, lien vers S2 filtrée ; contenu de ligne ; texte si vide ; top `SITE_TOP_CARDS` sur 7 j sous la ligne de référence | Ordre \|z\|, contenu de chaque ligne (15 signaux), top 10 des 3 segments et ligne de référence : identiques au snapshot. Limite à 10 : **non exercée** (8 signaux au plus par type dans la fixture). Compteurs des liens : voir B1 | ✅ sauf B1 |
| S1 fenêtre de 7 j | — (le GDD ne demande pas le statut de la fenêtre sur S1) | En mode J0, le tableau « 10 cartes les plus jouées (7 j) » repose sur une fenêtre incomplète de 2 jours, sans mention sur S1 (S2 et S3 l'indiquent) | ⚠️ **E6** |
| S2 | 11 colonnes dans l'ordre ; en-tête decks, statut, référence, `unranked_share`, lien S4 ; tri, URL | Colonnes : Carte, Usage, Delta, Écart à la référence, Winrate brut, Parties (winrate), Apparitions, Miroirs, Part évolution, Part héros, Signal du jour : ordre du GDD. En-tête complet. Une ligne par carte avec apparition (compte vérifié sur 15 vues) | ✅ |
| S3 | Tableau segment × fenêtre ; courbes (a) et (b) ; repères reset ; historique 14 j ; sélecteur de saison | Tout présent. Colonnes : usage, écart, `ref_c`, winrate brut, winrate face au segment (`g_in ≥ 100` sinon « — »), n, parties, delta d'usage, delta de l'écart. Repères « reset » aux jours partiels (vérifié). Historique : signaux des snapshots datés présents dans le dossier de données, sur `[D − 13, D]` | ✅ (B4 : étiquette coupée) |
| S4 | Définitions ; section « Pourquoi un écart à la référence » ; seuils lus dans le snapshot ; limites connues (rang à 3 h près, joueurs sortis du Top 1000, faux positifs, limites de M44) | Définitions et section présentes ; 40 seuils lus dans le snapshot. Limites : « à l'intervalle de collecte près » (sans « 3 h ») ; limites M44 : incertitude de la référence et poids d'une carte très jouée citées, **« la strate hors segment mélange des adversaires de forces différentes » absente** ; ajout non prévu : « ne tient pas compte du niveau des cartes ni des archétypes » | ❌ **E5** (partiel) |
| S5 | Texte Supercell mot pour mot + phrase « Site de fan… » ; pied de page partout | Identiques au caractère près sur 80 pages | ✅ |
| §10.8 règles communes | Lecture seule ; rien de calculé dans le navigateur ; aucun tag ; formats ; sélecteurs dans l'URL ; français ; pas de traceur ; 360 px | Conforme. Formats : « 12,3 % », « [a – b] », « +1,2 pt », « [−0,8 ; +3,2] », entiers avec espace fine. Arrondi : B2 | ✅ sauf B2 |
| §10.8 « pas de traceur tiers » | Pas de traceur ni de publicité | Aucun traceur. Les icônes sont chargées depuis `api-assets.clashroyale.com` : chaque visite de S1, S2 ou S3 envoie des requêtes d'image à un hôte tiers (décision du director, ARCHITECTURE §11.3) | ⚠️ **E4** (constat) |
| Clés `SITE_*` et seuils §10 | `SITE_STALE_AFTER_H = 30`, `SITE_SIGNALS_MAX = 10`, `SITE_TOP_CARDS = 10`, `SITE_DEFAULT_SEGMENT = 1000`, `SITE_DEFAULT_WINDOW = 7`, seuils M30–M40 | `tracker/config.py` et fixture : mêmes valeurs pour les 36 clés comparées. `site/src/config.ts` ne contient aucun seuil (nom du site et dimensions des courbes) | ✅ |

**Présent dans le site, absent du GDD (E9)** :
1. Bandeau rouge « Données synthétiques d'exemple (fixture de test) : aucun chiffre réel. » quand ni
   `SITE_DATA_DIR` ni `../data` n'existent : le build retombe alors sur la fixture `collect`. **C'est l'état
   actuel du dépôt** : tout build de cette branche (preview Vercel comprise) publie des chiffres synthétiques
   sous ce bandeau. Avec `SITE_DATA_DIR` pointant vers une fixture, le bandeau n'apparaît pas.
2. Paramètre `&signal=RISING|FALLING|ANOMALY` de S2 et ligne « Filtre : cartes avec un signal … (n) ».
3. Pages `/cartes/{id}/saison/{saison}` (décrites dans ARCHITECTURE §11.2, pas dans le GDD).
4. Sélecteur de segment de S1 porté dans l'URL (`/?segment=100`).
5. Mention « , non certifiée » dans la source ; section « Vie privée » de S5 ; lien d'évitement.

## 7. Contrôles non faits, et ce qu'il faut pour les faire

| Contrôle (§10.9 / T37) | Pourquoi non fait | Ce qu'il faut |
|---|---|---|
| 3 cartes × 3 segments × 1 jour recomptés (`decks`, `A`, `wins`, `losses`, `draws`, `Mi`) | Aucune donnée réelle dans le dépôt (pas de `data/`) | Snapshot et séries J0 commités par `j0-aggregates.yml` (après fusion sur `main`) **et** les combats sources : logs bruts de la release `j0-probe` (ou accès Supabase en production) |
| Invariants de M33 sur toutes les lignes publiées | idem | `data/site/series-*.json` réels |
| `sides_unranked`, `wins_opp_out`, `losses_opp_out`, `ref_wr`, puis `ref_c` et `wr_rel` de 3 cartes à 0,1 pt | idem | idem + combats sources |
| Mesures de calibration J0 (decks par segment, `sides_capped`, cartes au-dessus de `WINRATE_MIN_GAMES`, miroirs, égalités, `variants_x`, références, `unranked_share`, distribution des `wr_rel`) | idem | Champ `calibration` du snapshot J0 réel |
| Accès anonyme Supabase (critère 5) | Pas de base ni de clé | Projet Supabase avec la migration `20261114000000_card_stats.sql`, clé anonyme |
| 20 nombres, tags et site J0 **sur données réelles** | Faits sur fixtures seulement | `data/` réel, puis rejouer `scripts/t3.js`, `t4.js`, `t6.js` et le `grep` |
| Rendu des vraies icônes (taille, poids, échec de chargement) | URL d'icônes factices dans les fixtures ; requêtes externes bloquées pendant les tests | Snapshot réel et accès au CDN |
| Signaux « contradictoires », ANOMALY à `z = null`, troncature à `SITE_SIGNALS_MAX` | Cas absents des fixtures (couverts seulement par les tests unitaires existants, non recontrôlés) | Fixture ou snapshot contenant ces cas |
| Tri de la colonne « Signal du jour » (ordre des valeurs) | Seule la position des vides a été contrôlée | Contrôle dédié |
| Déploiement Vercel (preview, production, 404) | Hors environnement | T36 |
| `pytest` | `pytest` non installé ici ; hors périmètre du lot | — |

## 8. Bugs

Aucun bloquant, aucun majeur.

### B1 — mineur — S1 : le compteur du lien « Liste complète » ne correspond pas au nombre de lignes de S2
- Étapes : ouvrir `/` (build par défaut). Sous RISING, lire « Top 1000 (4) » et cliquer.
- Attendu : 4 lignes dans S2 filtrée (ou un compteur égal au nombre de lignes).
- Obtenu : `/cartes?segment=1000&signal=RISING` affiche « Filtre : cartes avec un signal RISING (3). » et
  3 lignes. De même FALLING « Top 500 (2) » → 1 ligne, « Top 1000 (2) » → 1 ligne.
- Constat : le compteur compte les signaux (3 j et 7 j), S2 compte les cartes après la règle « 7 j sinon 3 j ».

### B2 — mineur — Arrondi d'affichage au demi-dixième vers le bas
- Étapes : ouvrir `/cartes?segment=500&window=1`, ligne P.E.K.K.A, colonne « Winrate brut ».
- Attendu : intervalle « [54,1 – 62,6] » (le snapshot publie `winrate_ci = [0.540574, 0.6255]`, soit 62,55 %).
- Obtenu : « [54,1 – 62,5] ». Même effet sur S3 (`/cartes/26000004`) et sur 3 valeurs des séries de la
  saison 2026-10 (`/cartes/26000000/saison/2026-10` le 28/10 : 45,1 au lieu de 45,2 ;
  `/cartes/26000001/saison/2026-10` le 29/10 : 31,1 au lieu de 31,2 ; `/cartes/26000014/saison/2026-10`
  le 20/10 : 47,6 au lieu de 47,7).
- Fréquence : 3 valeurs sur 5 819 dans le snapshot de la fixture. Écart maximal : 0,1 point d'affichage.

### B3 — mineur — S2 : échec du chargement de `/data/snapshot.json` non géré
- Étapes : bloquer la requête `/data/snapshot.json` (réseau coupé après le chargement du HTML), ouvrir
  `/cartes?segment=100`.
- Attendu : la vue demandée, ou un message disant que la vue par défaut est affichée.
- Obtenu : erreur JavaScript non interceptée « Failed to fetch » ; la page affiche Top 1000 / 7 j alors que
  l'URL dit `segment=100` ; les sélecteurs et les en-têtes de tri ne répondent plus, sans message.

### B4 — mineur — S3 : étiquette « reset » coupée au bord droit
- Étapes : ouvrir `/cartes/26000021/saison/2026-10` à 360 px (ou sur bureau).
- Attendu : « reset » lisible au repère du 02/11.
- Obtenu : « rese » (texte coupé par le bord du SVG). Capture `s3_courbes_saison_2026-10_top1000_360.png`.

### B5 — mineur — S2 : le retour arrière ignore les changements de vue
- Étapes : `/` → `/cartes` → choisir Top 100 puis 3 j → bouton Précédent du navigateur.
- Attendu (usage courant) : revenir à la vue précédente du tableau.
- Obtenu : retour direct à `/` (l'URL est remplacée, pas empilée). Le GDD ne précise pas ce point.

### B6 — mineur (robustesse) — Jour invalide : le site liste les signaux si le snapshot en contient
- Étapes : construire le site avec un snapshot où `day_valid=false` et `signals` non vide (variante QA).
- Attendu (M42) : aucun signal listé ce jour-là.
- Obtenu : bandeau « Jour … incomplet » **et** 15 signaux sur S1, colonne « Signal du jour » remplie sur S2,
  historique S3 avec les signaux du jour. Capture `s1_jour_invalide_signaux_laisses.png`.
- Constat : le site s'en remet à `analyze` (ARCHITECTURE §11.7 : liste vide si `day_valid=false`) ; avec un
  snapshot conforme, le critère est tenu.

### B7 — mineur — `computed_at = null` : pas de bandeau de retard
- Étapes : snapshot avec `computed_at: null` et `last_run_at: null` (valeurs admises par le schéma).
- Obtenu : « calculées le — · dernière collecte — », bandeau de retard jamais affiché, quel que soit l'âge.
- Attendu : non spécifié par le GDD ; signalé parce qu'un snapshot sans date ne peut jamais paraître en retard.

### B8 — mineur — Accessibilité (axe-core)
- `landmark-unique` (modéré), S3 : les sections « Top 100 / 500 / 1000 » du tableau par fenêtre et celles des
  courbes portent le même nom accessible (3 doublons par page).
- `image-redundant-alt` (mineur), S1 et S2 : l'`alt` de l'icône répète le nom de la carte écrit juste à côté
  (10 et 24 occurrences). ARCHITECTURE §11.2 demande cet `alt`.
- Sans effet sur le score Lighthouse (100).

## 9. Retours d'ergonomie et points d'attention (hors bugs)

- **R1 — dépendance** : `npm audit` signale 1 vulnérabilité modérée sur `astro ≤ 7.4.6` (GHSA-mh32-jxcr-mh9f,
  GHSA-r3h5-4585-7x3w ; correctif `astro@7.4.12`, hors de la version épinglée 7.4.4). Le site est statique,
  sans adaptateur Node.
- **R2 — S4** : les valeurs sont affichées brutes : « z = 1.96 » (point décimal), « actif : true »,
  « fenêtre de [3,7] jours », « au plus {"1":0,"3":0,"7":1,"14":2} jours invalides ». Lisible par un
  développeur, moins par un joueur.
- **R3 — S2 à 360 px** : la colonne figée prend la moitié de l'écran ; il faut défiler 1 340 px pour lire
  les 10 colonnes ; l'écart à la référence n'est pas visible sans défilement. Sur S1, la colonne « Écart à la
  référence » du top 10 est coupée à 360 px (tableau de 491 px dans 326).
- **R4 — S3** : étiquettes d'axes des courbes ≈ 9 px à 360 px.
- **R5 — raisons d'un jour invalide** : affichées telles que publiées (`gap_too_long` dans la variante QA ;
  « M23 : écart de 8 h entre deux passages » dans la fixture). À relire sur les vraies valeurs de M26.
- **R6 — mode J0** : S2 et S3 affichent « incomplète (2 jours disponibles), 5 jours invalides exclus
  (07/11/2026, …) » : les jours hors période de la sonde sont présentés comme « invalides ». Sur S3, la ligne
  14 j énumère 10 dates dans l'en-tête de ligne.
- **R7 — icônes absentes** : quand l'image ne charge pas (cas des fixtures), le texte `alt` déborde du cadre
  de 36 px et se superpose en petit au-dessus du nom (visible sur toutes les captures). À revoir avec les
  vraies icônes.
- **R8 — URL invalide** : `?segment=42&sort=foo` reste affiché dans la barre d'adresse alors que la vue par
  défaut est montrée.
- **R9 — courbe 7 j** : une carte sans ligne un jour donné (aucune apparition) interrompt la courbe 7 j ce
  jour-là même si la fenêtre est complète (66 cas dans la saison 2026-10 de la fixture, dus à des cartes
  absentes d'un segment). À observer sur les données réelles.
- **R10 — pas de page 404 propre** dans `dist/` (une carte inconnue renvoie le 404 de l'hébergeur).
- **R11 — poids des captures** : `docs/qa/site_v1/` pèse 11 Mo (captures pleine page en ×2).

## 10. Fichiers

- Rapport : `docs/qa/SITE_V1.md`.
- Captures : `docs/qa/site_v1/*.png` (29 fichiers).
- Scripts : `docs/qa/site_v1/scripts/` — `server.js` (serveur statique local, chemins du dossier temporaire
  à adapter), `fmt.js` (mise en forme indépendante), `t1.js` (parcours, pied de page, requêtes), `t2.js`
  (bandeaux), `t3.js` (S2), `t4.js` (S3 et courbes), `t5.js` (S1, flèches et couleurs, S4), `t6.js`
  (20 nombres), `t7.js` (360 px, captures), `t8.js` (axe-core), `t9.js` (J0, navigation).
