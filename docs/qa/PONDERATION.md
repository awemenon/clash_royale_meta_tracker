# QA — Pondération des parties (lot L97, tâche T59 ; D108–D113)

- Date : 2026-11-19 · version testée : tête de `ccr-2232bcfa-undmu7` = `93b3591` · ancienne méthode simulée avec
  `origin/main` = `77c691e` (code du plafond, `recent_cap_v1`).
- Spec : `docs/GDD.md` v2.14 (M6, M30, M33, M35–M46, §10.8 « Textes de S4 liés à la pondération », §10.9) ;
  `docs/ARCHITECTURE.md` §11.10 ; migration `supabase/migrations/20261119000000_card_counts_weighted_d108.sql` ;
  `docs/snapshot.schema.json`.
- Données réelles : les 31 archives de la release `archive-2026-11` (runs 1–31, 17/11 10:45 → 19/11 20:17 UTC),
  retéléchargées par l'API GitHub publique (les 12 premières sont identiques octet pour octet à la copie locale
  plus ancienne). Données non fiables : lues avec `python -I`, scripts du QA rangés hors du dossier des archives.
- Base : Postgres 16.15 local (`initdb -E UTF8 --no-locale`, rôles `anon`/`authenticated` comme `ci.yml`),
  hors du scratchpad, arrêtée en fin de session. Outils : Node 22.23.4, Playwright 1.63 (Chromium 1243),
  Lighthouse 12.8.2, ffmpeg.
- Rien n'a été modifié dans le code, la spec, le design system ni les vidéos. `site/dist/` (ignoré par git) a
  été reconstruit à la fin avec la commande de la CI.

## 1. Verdict

**GO pour la PR**, avec une réserve sur la procédure de bascule : **B17 (majeur) est à corriger dans
ARCHITECTURE §11.10 avant que l'humain ne suive la procédure.** Le code fait ce que dit la spec v2.14 : sur
l'archive réelle, recalcul de toute la saison annoncé puis exécuté, 0 violation d'invariant, recomptage
indépendant identique (48/48 lignes de totaux, 18/18 cartes), Top 1000 pondéré = Σ min(n, 10) chaque jour,
2e exécution sans aucun changement, snapshot et série `/2` valides, `WILSON_N_MODE = "sum_w"`, textes de S4
identiques à la spec caractère pour caractère, Lighthouse accessibilité 100 partout.

B17 ne fausse aucune donnée : l'aperçu de l'étape 4 compare les nouveaux comptes à des lignes de l'ancienne
méthode calculées sur des données plus anciennes. En production, il affichera presque à coup sûr des
« ÉCARTS » en Top 1000, alors que la consigne actuelle dit « Un écart → ne pas aller plus loin ». L'humain
s'arrêterait donc sur un faux signal. Les autres points (B18–B20, A1–A4) sont mineurs.

| Gravité | Nombre | Bugs |
|---|---|---|
| Bloquant | 0 | — |
| Majeur | 1 | B17 (procédure §11.10, étape 4) |
| Mineur | 3 | B18 (en-tête de migration : 24 colonnes au lieu de 26), B19 (§11.10 étape 6 : « aucun commit » pas garanti), B20 (vidéos : chiffres par carte de l'ancienne méthode sous le libellé « pondérés ») |

## 2. Commandes, tests, builds (point 1)

| Commande | Résultat exact |
|---|---|
| `python -m pytest` sans base (`.venv`, Python 3.13.18) | `946 passed, 82 skipped in 41.29s` |
| `python -m pytest` avec `TEST_DATABASE_URL` (base migrée 1–4) | `1028 passed in 47.72s` (0 sauté) ; `tests/test_storage_contract.py -rs` seul : `139 passed` |
| `python -m tracker.{collect,quality,probe,analyze} --check` | 4 × `ok — config_hash=f5abbd810efdfd8a` |
| `cd site && npm ci` | `found 0 vulnerabilities` |
| `npx vitest run` | `Test Files 17 passed (17)` · `Tests 158 passed (158)` |
| `SITE_ALLOW_FIXTURE=1 npm run build && npm run check:dist` | `astro check` 0 error / 0 warning / 0 hint ; 127 pages ; `dist/ : 127 pages contrôlées, aucun tag, mention Supercell partout, stockage limité à « theme » après clic, aucun compte décimal ni texte de l'ancienne méthode` (lit `../data/` réel, snapshot `/1` de production) |
| `SITE_DATA_DIR=test/fixtures/collect npm run build && npm run check:dist` (D113 (2)) | 52 pages ; même message de `check:dist`, 52 pages |
| `SITE_DATA_DIR=<données /2 recalculées par le QA> npm run build && npm run check:dist` | 127 pages ; même message, 127 pages |

## 3. Migration 4 (point 2)

Base 1–3 contenant de vraies lignes de l'ancienne méthode : rejeu des 31 archives avec le code du plafond
(`77c691e`), passages remis à leur heure d'origine, `tracker.quality` (17 et 18/11), puis `tracker.analyze` de
l'ancien code à `--now 2026-11-18T03:50Z` puis `2026-11-19T03:50Z` (le calendrier de production). Résultat :
12 lignes `card_daily_totals` (15–18/11), 1 417 lignes `card_daily_stats`, `quality_daily` du 18/11 « valide —
ok=12/12 ».

| Vérification | Résultat |
|---|---|
| 1re application (`psql -v ON_ERROR_STOP=1`) | `COMMIT`, code 0 |
| 2e et 3e applications | `COMMIT`, code 0 ; empreinte md5 des deux tables et `pg_dump -s` identiques avant/après (seuls les jetons `\restrict` aléatoires de pg_dump diffèrent) : **idempotente** |
| Requête de contrôle 1 (fin de fichier) | **26 lignes** : 23 `numeric(14,6)` non nulles, `sides_raw integer`, 2 × `method text`, aucune `sides_capped` (voir B18 pour l'en-tête qui annonce 24) |
| Requête de contrôle 2 | `card_daily_totals 12 / incoherent 0 / autre_methode 0` ; `card_daily_stats 1417 / 0 / 0` |
| Conversion | `sides_raw = decks + sides_capped` sur les 12 lignes (ex. 18/11 Top 1000 : 10 910 + 25 196 = 36 106) ; `decks_w2 = decks`, `games_w2 = wins + losses` |
| Retour arrière (SQL de §11.10) sur lignes `recent_cap_v1` | code 0 ; les 12 + 1 417 lignes sont identiques à celles d'avant la migration, colonne par colonne (seul l'ordre physique des colonnes change : `sides_capped` en dernier) ; les tests de contrat de stockage **de l'ancien code** passent sur cette base (`118 passed`) |
| Retour arrière sur une base qui a des lignes pondérées | refusé : `ERROR: retour arrière refusé : des lignes pondérées existent …`, rien n'est modifié |
| Ordre inversé (nouveau code sur le schéma 1–3) | `UndefinedColumn: column "method" does not exist`, aucune ligne ni aucun fichier modifié |
| Ancien code sur le schéma migré (ex. publication lancée par erreur entre les étapes 2 et 3) | `NotNullViolation … games_wr_w2`, aucune ligne modifiée |

## 4. Recalcul de bout en bout sur l'archive réelle (point 3)

### 4.1 Aperçu puis exécution réelle

Base « tout l'archive » (§3), migration 4, puis le nouveau code (`--root` sur une copie des fichiers
produits par l'ancien code : snapshots `2026-11-17` et `2026-11-18` en `/1`, série `/1`).

- `analyze --dry-run` : `recalcul de saison 2026-11 : méthode(s) trouvée(s) recent_cap_v1 → player_weight_v1 ;
  jours 2026-11-03 … 2026-11-18 (16)` ; 3 888 lignes de cartes, 48 de totaux ; `fichiers seraient écrits : 3` ;
  `snapshots régénérés (autre méthode) : 2026-11-17` ; **`invariants M33 : 0 violation(s)`** ; **`contrôle Top
  1000 … sur 4 / 4 jour(s)`** (decks pondéré = ancien decks plafonné, sides_raw = ancien decks + sides_capped) ;
  durée 4,4 s. Base et fichiers inchangés (empreintes md5 identiques avant/après).
- `analyze` réel : même résumé, 0 violation, 4,8 s ; `select method, count(*)` → `player_weight_v1 | 48`
  (totaux) et `player_weight_v1 | 3888` (cartes), aucune autre méthode ; 3 fichiers réécrits (snapshots 17 et
  18/11 en `card_snapshot/2`, `series-2026-11.json` en `card_series/2`).
- 2e exécution : `jours recalculés ['2026-11-16', '2026-11-17', '2026-11-18'] … fichiers écrits : 0`, aucun
  recalcul de saison annoncé, fichiers identiques octet pour octet, valeurs en base identiques (seul
  `computed_at` est réécrit).

| Jour | Top 1000 : decks ancien → pondéré | sides_raw | part retirée | Σ min(n, 10) (QA) |
|---|---|---|---|---|
| 15/11 | 4 096 → 4 096,000000 | 5 784 | 29,2 % | 4 096 |
| 16/11 | 8 067 → 8 067,000000 | 15 128 | 46,7 % | 8 067 |
| 17/11 | 10 572 → 10 572,000000 | 32 850 | 67,8 % | 10 572 |
| 18/11 | 10 910 → 10 910,000000 | 36 106 | 69,8 % | 10 910 |

Le 18/11 donne **10 910** et non 10 553 (chiffre de production) parce que cette base contient les runs 27–31
du 19/11 (rangs remplis et combats arrivés après la publication). **Vérifié** : une base rejouée avec les runs
1–26 seulement (état de la production à 12:11 le 19/11) redonne exactement **10 553 decks et 35 448 côtés
bruts** avec l'ancien code, et l'aperçu pondéré y trouve `10553.000000 → 10553.000000` (Top 1000, 3/3 jours).
L'écart est donc expliqué, comme le prévoit §10.9.

### 4.2 Recomptage indépendant

Script du QA en Python pur (fractions exactes, psycopg seulement, aucun import de `tracker`), écrit d'après
M28–M34 : côté candidat = `pathOfLegend` et rang stocké 1–1000 ; `n(p, d)` = côtés candidats du joueur ce jour
UTC ; `w = min(1, 10/n)` ; segment par le rang stocké du côté ; miroir si le deck adverse contient la carte.

| Contrôle | Résultat |
|---|---|
| `decks`, `sides_raw`, `decks_w2` des 48 lignes de totaux (16 jours × 3 segments) | **48/48 identiques** (`sides_raw` exact, pondérés à ≤ 1e-6) ; par exemple 18/11 Top 100 : `decks` 799,748863, `sides_raw` 2 610, `decks_w2` 419,093992 |
| `A`, `Mi`, `wins`, `losses`, `draws`, `games_wr_w2` : 3 cartes tirées au hasard × 3 segments × 2 jours (17 et 18/11) | **18/18 identiques**, par exemple 17/11 Top 100, carte 26000024 : A 16,052632 · Mi 0,526316 · wins 9 · losses 6,526316 · games_wr_w2 10,263158 |
| Top 1000 = Σ min(n, 10) | égalité exacte les 16 jours |
| 5 joueurs tirés au hasard le 18/11 | n = 2, 2, 33, 11, 21 → Σw = 2, 2, 10, 10, 10 = min(n, 10) |
| Ancien plafond recompté par le QA (10 plus récentes, `battle_time` décroissant puis `battle_id`) | identique aux lignes de l'ancien code (ex. 18/11 : 860 / 4 146 / 10 910) |
| Wilson `sum_w` recalculé par le QA (formule M37, `n = W`) | 3 590 intervalles (usage et winrate, toutes cartes, fenêtres, segments) du snapshot du 18/11 : **0 écart** > 2e-6 ; aucun n'est égal à l'intervalle de Kish |

Exemple : Knight (26000000), Top 1000, fenêtre 1 j : `k = 2 634,071179`, `W = 10 910` → [0,233498 ;
0,249557], valeur publiée identique. En Kish, `n_eff = 10 910² / 5 268,207 = 22 593,7` donnerait [0,2359 ;
0,2471], plus étroit : c'est bien le mode `sum_w` qui est publié.

### 4.3 Snapshot et série `/2`

| Contrôle | Résultat |
|---|---|
| Validation par `docs/snapshot.schema.json` (jsonschema 4.26, draft 2020-12, racine et branche ciblée) | `2026-11-18.json` et `2026-11-17.json` (`card_snapshot/2`) : 0 erreur ; `series-2026-11.json` (`card_series/2`) : 0 erreur ; les `/1` de l'ancien code et de production : 0 erreur |
| `thresholds.CARD_STATS_METHOD` / `WILSON_N_MODE` | `"player_weight_v1"` / `"sum_w"` (les deux snapshots) ; série : `card_stats_method = "player_weight_v1"` |
| Champs de totaux (5 fenêtres × 3 segments) | `sides_raw` (entier), `weight_removed_share`, `decks_w2`, `games_w2`, `games_opp_out_w2` partout ; `games_wr_w2` et `g_out_w2` sur chaque carte ; les 48 lignes de la série ont `sides_raw` et `weight_removed_share` |
| `sides_capped`, `capped_share` | 0 occurrence dans les 3 fichiers |
| Décimales | au plus 6 |
| `"kish"` comme valeur | 0 occurrence. Mais la chaîne `kish` apparaît dans des **noms de clés** du bloc `calibration` (`decks_n_eff_kish`, `winrate_n_eff_kish_over_w_median`) : voir E2 |
| Snapshot conservé régénéré (`2026-11-17`) | `/2`, `CARD_STATS_METHOD` présent, `last_run_at` repris de l'ancien fichier (`2026-11-18T02:17:20Z`), `computed_at` = maintenant (conforme à §11.10 (4)) |

## 5. Écart Top 100 / Top 500 (point 4, D112)

Mesure sur **les mêmes combats** (base complète), ancien plafond recompté contre pondération. Les joueurs-jours
sont séparés en deux groupes : « constants » (tous leurs côtés candidats du jour sont dans le segment `S`, ou
aucun) et « changeants » (une partie seulement dans `S`).

| Jour | Segment | Ancien | Pondéré | Écart | Écart dû aux constants | Écart dû aux changeants | Joueurs changeants |
|---|---|---|---|---|---|---|---|
| 03–14/11 | Top 100 / 500 | 0 à 986 | identique | 0 | 0 | 0 | 0 à 2 |
| 15/11 | Top 100 | 515 | 515,205 | +0,205 (+0,04 %) | 0 | +0,205 | 6 |
| 15/11 | Top 500 | 2 047 | 2 046,283 | −0,717 (−0,04 %) | 0 | −0,717 | 15 |
| 16/11 | Top 100 | 696 | 696,482 | +0,482 (+0,07 %) | 0 | +0,482 | 5 |
| 16/11 | Top 500 | 3 544 | 3 546,000 | +2,000 (+0,06 %) | 0 | +2,000 | 35 |
| 17/11 | Top 100 | 781 | 741,116 | −39,884 (**−5,11 %**) | 0 | −39,884 | 53 |
| 17/11 | Top 500 | 4 043 | 3 845,018 | −197,982 (**−4,90 %**) | 0 | −197,982 | 235 |
| 18/11 | Top 100 | 860 | 799,749 | −60,251 (**−7,01 %**) | 0 | −60,251 | 80 |
| 18/11 | Top 500 | 4 146 | 3 970,009 | −175,991 (**−4,24 %**) | 0 | −175,991 | 281 |

**Oui, l'écart s'explique entièrement par les joueurs qui changent de segment dans la journée** : la
contribution des joueurs « constants » est identique au millième près (0 exactement, en fractions), tout
l'écart vient des « changeants ». Avant le 17/11, les rangs stockés viennent presque tous du seul classement
du premier passage (17/11 10:45), donc presque personne ne change de segment. Dès que la collecte relève le
classement toutes les 2 h (17 et 18/11), 53 à 80 joueurs changent de segment en Top 100, 235 à 281 en Top 500,
et le plafond surcomptait les segments hauts (parties de fin de journée, jouées à un meilleur rang). C'est
l'effet voulu de D112 (1). Il faut donc s'attendre à −4 à −7 % chaque jour en régime normal : le critère
« < 2 % » du §10.9 v2.14 ne peut pas tenir en Top 100/500 (voir E1).

## 6. Site (point 5)

### 6.1 Textes de S4 (§10.8)

Comparaison automatique : chaque texte « Nouveau » de T1–T9 est extrait du GDD, débarrassé des `**` et des
`` ` ``, les `{CLÉ}` remplacées par `thresholds` du snapshot, puis cherché tel quel dans le texte rendu de
`/methode/` (Playwright, `innerText`).

| Texte | Données `/2` réelles | Fixtures `/2` | Remarque |
|---|---|---|---|
| T1, T2, T3, T4, T5, T6, T7 (2 fragments), T8, T9 | **identiques caractère pour caractère** | identiques | apostrophes droites, `PER_PLAYER_DAILY_CAP` etc. en `<code>`, libellés en `<strong>` (« Deck compté », « Pondération », « Usage », « Winrate », « Intervalles ») |
| T2b | « Fenêtre de 7 j, Top 1000 : 36 106 decks joués, qui comptent pour 10 910 après pondération (69,8 % du poids retiré). » | « … 74 520 decks joués, qui comptent pour 46 574 … (37,5 % …) » | dans le même `<li>` que T2 ; valeurs = totaux de la fenêtre 7 j du Top 1000 (`sides_raw` 36 106, `decks` 10 910 tronqué, `weight_removed_share` 0,697834 → 69,8 %) ; séparateur des milliers U+202F |
| T2b avec un snapshot `/1` (production actuelle) | absente | — | conforme (« omise si `sides_raw` manque ») |
| Variante `PER_PLAYER_DAILY_CAP = 8` (snapshot modifié, aucun changement de code) | « au plus 8 parties », « 8 / n », « jamais plus de 8 parties par jour » dans T2 et T9 | — | conforme |
| Seuils affichés | tableau égal à `thresholds`, dont `CARD_STATS_METHOD player_weight_v1`, `WILSON_N_MODE sum_w` | | |

### 6.2 Comptes tronqués, « < 1 », anciens textes, lecture `/1` et `/2`, mélange de méthodes

| Contrôle | Résultat |
|---|---|
| Troncature (S3, Ram Rider 26000051, Top 500, 7 j) | apparitions 70,07777 → « 70 », decks 3 970,009384 → « 3 970 », parties 67,726307 → « 67 », `g_in` 44,948614 → « n = 44 » (un arrondi aurait donné 68 et 45) |
| « < 1 » (même carte, Top 100 : apparitions 0,47619) | « < 1 / 799 », « n = < 1 » ; `decks` 799,748863 → « 799 » |
| « plafond » (toute casse) et « les plus récents » dans `dist/` | **0 fichier** pour les 3 builds (données `/2`, fixtures, données `/1` de production) ; 0 occurrence dans `site/src/` hors tests |
| `sides_capped` / `capped_share` dans `dist/` | 0 pour les builds `/2` et fixtures ; 1 pour le build sur les données `/1` actuelles : `dist/data/snapshot.json`, copie brute du snapshot de production (donnée, pas texte affiché ; disparaît après la bascule) |
| Lecture `/1` et `/2` | les deux se construisent ; S1, S2, S3, S4 sans erreur JS (les seules erreurs console sont les icônes de cartes de `api-assets.clashroyale.com`, inaccessibles depuis cet environnement) |
| S3 sans mélange de méthodes | snapshot conservé `2026-11-17` en `/1` à côté d'un `2026-11-18` en `/2` → le 17/11 passe dans « Pas de données : 17/11/2026, … » ; série `/1` avec un snapshot `/2` → « Pas de données : la série de cette saison a été calculée avec une autre méthode de comptage que les chiffres du jour. » et aucune courbe |
| 360 px (S4) | `scrollWidth` = 360, pas de défilement horizontal |

### 6.3 Lighthouse accessibilité (Chromium `/opt/pw-browsers/chromium`)

| Page | Bureau | Mobile |
|---|---|---|
| S4 `/methode/`, données `/2` réelles | 100 | 100 |
| S2 `/cartes/`, données `/2` réelles | 100 | 100 |
| S3 `/cartes/26000051/` (avec « < 1 » et « Pas de données »), données `/2` | 100 | 100 |
| S4 et S2, fixtures | 100 / 100 | 100 / 100 |

Aucun audit en échec (contraste des couleurs compris).

## 7. Vidéos `motion/` (point 6)

Images extraites (ffmpeg) : portrait 9 s, 12,5 s, 16 s (scène « parties → decks »), 85 s (fin) ; paysage
10,5 s (contexte) et 78 s (fin). Fichiers dans `docs/qa/ponderation/motion-*.png`.

| Vidéo | Textes de la pondération lus à l'image |
|---|---|
| Portrait, scène « parties → decks » | « 21 515 PARTIES jouées par le Top 1000 en Path of Legends » → entonnoir → « 10 PARTIES AU PLUS / de poids par joueur et par jour / au-delà, chaque partie compte pour 10 / n » → « SOIT 10 553 DECKS PONDÉRÉS » → « 1 deck = 1 partie d'un joueur du Top 1000, pondérée », « Top 1000 vs Top 1000 → 2 decks », « Top 1000 vs Hors Top 1000 → 1 deck » |
| Portrait, fin | « Fût à barbare règne sur le Top 1000 · présent dans plus d'un deck sur trois · 35,8 % » ; « 21 515 parties collectées · 10 553 decks pondérés » |
| Paysage, contexte | « ON A ANALYSÉ 10 553 DECKS PONDÉRÉS » |
| Paysage, fin | « Barbarian Barrel règne sur le Top 1000 · présente dans plus d'un deck sur trois (35,8 %) » ; « 10 553 decks pondérés · combats du 18 novembre 2026 » |

Plus de « maximum 10 parties » ni de « 1 deck = 1 joueur dans 1 partie » : la règle de §10.8 sur les vidéos
est respectée pour le vocabulaire. Les **chiffres** restent ceux de l'ancienne méthode (B20). L'en-tête des
deux `index.html` le signale (« À RELIRE après le recalcul de la saison »).

## 8. Procédure de bascule §11.10, relue comme l'humain la suivra (point 7)

Ordre vérifié en local : migration avant fusion (§3 : sans effet sur l'ancien code tant qu'il n'écrit pas ;
s'il écrit par erreur, échec sans écriture), aperçu sans écriture (§4.1), publication qui recalcule tout en une
transaction, 2e exécution sans recalcul de saison. Retour arrière testé dans les deux cas (accepté si rien de
pondéré n'est écrit, refusé sinon). La collecte de 2 h n'écrit pas dans `card_daily_*`. Le rejeu et la
collecte fonctionnent avec les deux schémas (le rejeu tourne sur 1–3, la garde de gel ne lit que `max(day)`).
L'aperçu `analyze-preview.yml` n'existe sur `main` qu'après la fusion, ce qui colle avec l'étape 4.

Points qui gênent une exécution à la lettre :

- **B17 (majeur), étape 4.** Le « contrôle Top 1000 » compare le `decks` pondéré, calculé sur les combats
  **actuels**, à l'ancien `decks` **stocké**, calculé lors de la dernière analyse de chaque jour (les jours
  plus anciens que `D − 2` sont figés depuis). Tout combat arrivé ensuite, et tout rang rempli ensuite (M30 (6)),
  crée un écart qui n'a rien à voir avec la méthode. Reproduction sur l'archive réelle, au calendrier de la
  production : runs 1–10 → ancien `analyze` à 18/11 03:50 ; runs 11–26 → ancien `analyze` à 19/11 12:11 ;
  runs 27–31 → migration 4 → `analyze --dry-run`. Sortie obtenue : `contrôle Top 1000 … sur 0 / 4 jour(s) de
  l'ancienne méthode ; ÉCARTS : [('2026-11-15', 3928 → 4096), ('2026-11-16', 8041 → 8067), ('2026-11-17',
  10497 → 10572), ('2026-11-18', 10553 → 10910)]`. Attendu : le contrôle passe, ou la consigne explique ce
  cas. En production, le 15/11 est figé depuis le 18/11 (ligne publiée 3 957) et la collecte a continué :
  le contrôle échouera, et la consigne « Un écart → ne pas aller plus loin » arrêtera la bascule. Le
  contrôle juste est celui du §10.9 (Σ min(n, 10) recalculé sur les combats actuels, comme au §4.2), ou une
  comparaison à l'ancienne méthode **recalculée** sur les mêmes combats. Le director et l'architecte tranchent.
- **B18 (mineur).** L'en-tête de la migration (mode d'emploi, étape 2) annonce « 24 colonnes attendues ».
  Le pied du fichier et §11.10 étape 2 disent 26, et la requête en rend **26**. Un humain qui suit l'en-tête
  croira à une erreur.
- **B19 (mineur), étape 6.** « Une 2e exécution manuelle de `site-data.yml` → données inchangées : aucun
  commit ». Ce n'est vrai que si aucun passage de collecte n'a eu lieu entre les deux exécutions. Le snapshot
  porte `last_run_at` (début du dernier passage `ok`), et seul `computed_at` est ignoré dans la comparaison
  (`json_would_change`). Un passage de 2 h entre les deux exécutions, ou des combats tardifs du jour `D`,
  produisent donc un commit légitime. Constaté à la lecture du code ; en local, sans nouveau passage, la 2e
  exécution n'a rien écrit. Préciser « lancer la 2e exécution avant le passage de collecte suivant », ou
  « aucun recalcul de saison annoncé » comme seul critère.
- **A1 (ambiguïté), entre l'étape 3 et l'étape 5.** La fusion modifie `site/` : Vercel reconstruit le site de
  production (push de l'humain, ou Ignored Build Step franchi) avec le nouveau texte de S4 (« Pondération »)
  sur le snapshot `/1` (chiffres du plafond). Pendant ce délai, la méthode décrite n'est pas celle des chiffres
  affichés (T2b est omise, rien d'autre ne le signale). C'est court si les étapes 3 à 5 s'enchaînent, mais la
  procédure ne le dit pas.
- **A2 (ambiguïté), arrêt à l'étape 4.** Si l'aperçu est refusé, la PR est déjà fusionnée et
  `SITE_DATA_ENABLED = false`. La procédure ne dit pas quoi faire : revenir sur la fusion avant de remettre
  la publication ? Combien de temps laisser le site figé (bandeau de retard après 30 h) ? Lancer le retour
  arrière SQL tout de suite ou après le revert ?
- **A3 (information).** Après la bascule, les chiffres publiés du 18/11 changent pour toute la saison :
  Top 1000 du 18/11 ≈ 10 910 sur les données au 19/11 20:17, contre 10 553 publiés (combats et rangs arrivés
  depuis). C'est le comportement voulu de M41, mais les vidéos et `docs/studio` citent 10 553.
- **A4 (information).** La garde « avant le reset du 2026-12-07 08:00 » et la limite de la purge du
  2026-12-10 08:17 sont claires. Le jour du reset (02/11) n'a aucun combat après 08:00 dans l'archive :
  le recalcul porte sur 03 → 18/11 (16 jours), comme annoncé.

## 9. Conformité au GDD v2.14

| Mécanique | Attendu (GDD v2.14) | Constaté | Conforme |
|---|---|---|---|
| M6 / M30 | `w = min(1, 10/n)` sur tous les côtés candidats, aucun écarté, indépendant de l'ordre | recomptage indépendant identique (48/48, 18/18), 5 joueurs Σw = min(n, 10), Top 1000 = Σ min(n, 10) sur 16 jours ; tests de permutation présents | ✅ |
| M33 | comptes pondérés à 6 décimales, `sides_raw` entier, Σw², invariants à tolérance | 0 violation (aperçu et exécution réels) ; contraintes SQL de la migration 4 respectées par 3 888 + 48 lignes réelles ; ≤ 6 décimales dans les JSON | ✅ |
| M35 | fenêtres = somme des valeurs stockées | non recompté indépendamment sur une fenêtre de plusieurs jours (sur les données réelles, seul le 18/11 est valide : toutes les fenêtres du snapshot valent le jour 18/11) | ⚠️ non vérifiable sur ces données |
| M37 | Wilson sur `n = W` (`sum_w`), `kish` jamais publié | 3 590 intervalles recalculés : tous `sum_w` ; `thresholds.WILSON_N_MODE = "sum_w"` ; `check_publishable` refuse un autre mode | ✅ (voir E2) |
| M38 | seuils sur sommes pondérées, `n` affiché tronqué, « < 1 » | constaté sur S3 (§6.2) ; 199,6 → « volume insuffisant » couvert par les tests | ✅ |
| M41 | recalcul de toute la saison (jours ≥ C) sur méthode différente, une transaction, snapshots conservés régénérés, 2e exécution sans recalcul | constaté (§4.1) ; échec sans écriture si schéma ancien | ✅ |
| M41 (§10.9 « Recalcul de la saison ») | `series-2026-11.json` sans `sides_capped`, avec `sides_raw` et `weight_removed_share` ; `2026-11-18.json` régénéré | ✅ |
| §10.8 S4 T1–T9, T2b | textes exacts, valeurs lues dans `thresholds` | identiques caractère pour caractère ; variante `CAP = 8` conforme | ✅ |
| §10.9 « Pondération sur données réelles » | Top 1000 = Σ min(n, 10) ; 10 553 / 35 448 le 18/11 « sinon écart expliqué » ; Top 100/500 « à moins de 2 % » | Top 1000 ✅ (10 553 / 35 448 reproduits exactement avec les runs 1–26) ; Top 100/500 : −4,2 à −7,0 % les 17 et 18/11 | ❌ sur le critère tel qu'écrit (E1) |
| Config | `PER_PLAYER_DAILY_CAP = 10`, `…_ENABLED = true`, `CARD_STATS_METHOD = "player_weight_v1"`, `WEIGHT_DECIMALS = 6`, `WEIGHT_TOL_REL = 1e-9`, `WEIGHT_TOL_PER_TERM = 1e-6`, `WILSON_N_MODE = "sum_w"`, `CI_Z = 1.96`, `USAGE_MIN_DECKS = 200`, `WINRATE_MIN_GAMES = 100`, `WINRATE_CONFIDENT_GAMES = 400`, `CARD_STATS_RECOMPUTE_DAYS = 2`, `ANALYZE_TIME_UTC = "03:50"` | mêmes valeurs dans `tracker/config.py` et dans `thresholds` du snapshot | ✅ |

Écarts constatés (numérotés pour ce rapport ; je constate, je ne tranche pas) :

- **E1** — §10.9 « Pondération sur données réelles » demande encore `decks` Top 100/500 « à moins de 2 % de
  l'ancien plafonné (sinon rapport au director) ». D112 (1) dit que ce critère ne vaut que pour le Top 1000 et
  qu'il faut le préciser dans la spec. La v2.14 ne l'a pas encore fait. Mesuré : −4,2 à −7,0 % (§5).
- **E2** — §10.9 « Snapshot » : « aucun fichier publié de `data/` ne porte `"kish"` ». Aucune valeur `"kish"`,
  mais le bloc `calibration` du snapshot publie deux clés qui contiennent ce mot et des tailles de Kish :
  `decks_n_eff_kish` (ex. 22 593,66 en Top 1000 le 18/11) et `winrate_n_eff_kish_over_w_median` (≈ 1,5–1,6).
  C'est la « mesure » prévue par M37, mais une recherche littérale de « kish » dans `data/` les trouve. Le
  game-designer dit si c'est voulu.
- **E3** — dans le jeu mais pas dans la spec : la phrase S3 « Pas de données : la série de cette saison a été
  calculée avec une autre méthode de comptage que les chiffres du jour. » et « Pas de données : {dates}. »
  (textes provisoires, D113 (1), à fixer par le game-designer).
- **E4** — M38 décrit l'affichage d'un compte « < 1 », et le format `n = …` des cellules donne « n = < 1 ».
  Conforme à la lettre, mais le rendu combiné n'est écrit nulle part (voir R2).

## 10. Conformité au design system

- Diff `origin/main..HEAD` sur `site/src` : aucune couleur (`#rrggbb`, `rgb(`, `hsl(`), taille en `px`, police
  ni `font-size` ajoutée hors `src/ui/`. Les nouveaux textes réutilisent les éléments existants : `<li>` avec
  `<strong>`/`<code>` via le nouveau `RichText.astro` (pas de style propre), classes `small muted` pour
  « Pas de données ». Aucun écart `U…` constaté.
- Contraste : l'audit `color-contrast` de Lighthouse passe sur S2, S3 et S4 (bureau et mobile), y compris le
  texte `small muted` de « Pas de données ».
- Non refait ici (aucun composant interactif modifié par L93) : navigation au clavier, focus visible,
  comparaison aux maquettes `docs/design/captures/`, parcours `PA…`.

## 11. Bugs

### B17 — majeur — l'aperçu de bascule signale de faux écarts Top 1000 en production (§11.10 étape 4)
- Reproduction : §8, premier point (rejeu réel au calendrier de la production, puis `analyze --dry-run`).
- Attendu : « 0 violation » et contrôle Top 1000 vérifié, ou une consigne qui distingue un écart de données
  d'un écart de méthode.
- Obtenu : `contrôle Top 1000 … 0 / 4 jour(s) ; ÉCARTS : …`. La consigne « Un écart → ne pas aller plus loin »
  arrêterait une bascule saine. Les données ne sont pas touchées (l'aperçu n'écrit rien).

### B18 — mineur — nombre de colonnes attendu incohérent dans la migration 4
- `supabase/migrations/20261119000000_card_counts_weighted_d108.sql`, mode d'emploi étape 2 : « 24 colonnes
  attendues ». Pied du même fichier et ARCHITECTURE §11.10 étape 2 : 26. Mesuré : 26.

### B19 — mineur — « aucun commit » à la 2e exécution de l'étape 6 n'est pas garanti
- Le snapshot change avec `last_run_at` dès qu'un passage de collecte a eu lieu entre les deux exécutions
  (lecture du code : seul `computed_at` est ignoré). Attendu d'après §11.10 : aucun commit. Obtenu (prévu) :
  un commit légitime si la collecte a tourné entre-temps. Non rejoué avec un passage intermédiaire.

### B20 — mineur — vidéos : chiffres par carte de l'ancienne méthode sous le libellé « pondérés »
- `motion/index.html`, `motion/portrait/index.html` et leurs MP4. Le total 10 553 est juste (Top 1000 : il
  est égal sous les deux méthodes, à données égales). Mais l'usage, le winrate et la référence de chaque carte
  viennent du snapshot `/1`. Recalculé en pondéré sur les mêmes combats (runs 1–26, état de la production) :
  Fût à barbare 35,8 → **36,2 %**, winrate 61,7 → **58,9 %** ; Boule de feu 22,1 → 23,1 % ; référence
  `REF_WR` 61,1 → **58,5 %**. L'ordre du Top 10 ne change pas. Après la bascule, le 18/11 vaudra en plus
  ≈ 10 910 decks (A3). Les vidéos sont hors spec et ne sont pas publiées par le site : à rendre de nouveau
  avant toute diffusion (leur en-tête le prévoit).

## 12. Équilibrage et ergonomie (hors bugs)

- **R1** — La part de poids retirée est forte : 69,8 % en Top 1000 le 18/11 (36 106 côtés pour 10 910 decks
  pondérés). La phrase T2b le montre honnêtement. Le rapport `n_eff / W` vaut environ 2,07 (decks) et
  1,5–1,6 (winrate médian). C'est un bon point de départ pour la variance par grappes prévue par D111.
- **R2** — « n = < 1 » se lit mal. « n < 1 » serait plus naturel (texte à fixer par le game-designer).
- **R3** — Vidéo portrait : « 10 PARTIES AU PLUS / de poids par joueur et par jour » est maladroit (le titre
  se lit « 10 parties au plus », le sous-titre corrige). L'exemple « Top 1000 vs Top 1000 → 2 decks » n'est
  exact que si les deux joueurs ont au plus 10 parties ce jour-là.
- **R4** — L'écart Top 100/500 de −4 à −7 % baisse les volumes des petits segments d'autant. Avec les seuils
  actuels (`USAGE_MIN_DECKS = 200`), le Top 100 en 1 j reste au-dessus (≈ 800 decks pondérés). Rien à changer
  maintenant, à suivre à la recalibration.
- **R5** — Les winrates bruts baissent nettement avec la pondération (référence Top 1000 du 18/11 : 61,1 % →
  58,5 %) : les parties du matin, contre d'autres adversaires, comptent désormais. Utile à expliquer aux
  lecteurs des anciennes publications.

## 13. Captures (`docs/qa/ponderation/`)

`s4-methode-donnees-reelles-v2.png` (haut de page), `s4-methode-360px.png`, `s4-methode-snapshot-v1.png`
(snapshot de production `/1`, sans T2b), `s1-accueil-donnees-reelles-v2.png`, `s2-cartes-top100-7j-v2.png`,
`s3-carte-26000000-v2.png`, `s3-carte-26000051-top100-v2.png` (« < 1 »), `motion-portrait-9s.png`,
`motion-portrait-12.5s.png`, `motion-portrait-16s.png`, `motion-portrait-fin-85s.png`,
`motion-paysage-10.5s.png`, `motion-paysage-78s.png`. Les icônes de cartes ne se chargent pas dans cet
environnement (réseau) : cadres vides sur S1–S3.
