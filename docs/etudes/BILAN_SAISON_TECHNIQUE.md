# Étude technique — bilan de saison (v0.2.1 « Archivage de saison »)

> Lot L101, décisions D139 et D140. Auteur : game-architect. Date : 2026-12-06.
> **Étude sans engagement.** Elle ne modifie ni la spec (`docs/GDD.md` v2.16, §10 bis, M49–M60),
> ni l'architecture (`docs/ARCHITECTURE.md`), ni `docs/TASKS.md`, ni le code. Elle donne des **faits
> mesurés** sur les données réelles de novembre pour Q56, Q57 et Q63, propose un pipeline et une
> découpe en tâches, et liste en §9 les points où la spec v2.16 devrait bouger.

## 0. En bref

- **Le rejeu d'une saison est rapide et fidèle.** Les 216 archives réelles (`archive-2026-11` :
  164 ; `archive-2026-12` : 52 au 05/12 06:18 ; 244,6 Mo compressés) se rejouent **en mémoire** en
  **2 min 50 s à 3 min 50 s** sur 4 cœurs (un seul utilisé), avec **0,92 Go** de mémoire au plus.
  Elles donnent 395 125 combats et 5,16 M d'observations. Un rejeu **arrêté, pour chaque jour, à
  l'heure de son dernier recalcul** retrouve **exactement** les lignes publiées de `card_daily_totals`
  (`sides_raw` et `decks`) : **90 lignes jour × segment sur 90**, du 02/11 au 02/12 (§2.3). Pour
  novembre au complet (≈ 274 passages, ≈ 310 Mo, jusqu'au passage du 10/12 à 02:17), on prévoit
  **≈ 4 à 7 min** et **≈ 1,2 Go** sur un runner `ubuntu-latest`. C'est la réponse à Q57 : un
  workflow manuel suffit largement.
- **Le chemin de rejeu actuel (`collect --replay`) ne convient pas en l'état.** (1) Il prend
  l'heure réelle comme horloge : rejoué après le 10/12, il **écarterait tous les combats de
  novembre** (coupure M27 du jour du rejeu). C'est le point (2) de D140. (2) Avec `FileStorage`, il
  ralentit à mesure que la base grossit : 24 passages prennent 2 min 11 s, à 5–7,5 s par passage
  dès 57 000 combats, soit **≈ 1 à 2 h** extrapolées pour une saison. Je propose un rejeu dédié, en
  flux, sans stockage (§2.4).
- **Taille du bilan (Q56)** : un prototype aux champs de M51–M57, avec les vrais effectifs de
  novembre et les plafonds de la spec, pèse **0,80 Mo** (178 Ko en gzip), sans `vs_previous`. Avec
  `vs_previous` (≈ +60 Ko) et une saison de 35 jours où tous les plafonds sont atteints, on arrive
  à **≈ 0,87 Mo**. La marge sous `SEASON_SUMMARY_MAX_BYTES = 1 000 000` n'est plus que de 13 %. Les
  plafonds sont atteints en Top 1000 et en Top 500 : 365 et 175 decks publiables pour 150 écrits,
  78 archétypes pour 60. Je propose de garder les plafonds et de porter la limite à **1,5 Mo**, ou
  de passer `SEASON_PAIRS_PER_CARD` à 3 (§3.3).
- **Contrôle M59 (4) : il échouerait sur novembre.** Rejoué jusqu'au 05/12, le bilan s'écarte des
  `decks` en base de **3,7 % le 28/11** en Top 1000 (8 253 decks) et de 2,7 % le 27/11 :
  **11 lignes jour × segment sur 90 dépassent 1 %**. Ces écarts viennent de combats arrivés après
  le gel du jour (§2.3). Je propose de comparer **à l'instant de gel** (égalité exacte mesurée) et
  de ne garder l'écart final qu'à titre d'information (écart E1, §9).
- **`season_summary` (Q63)** : une ligne témoin par saison. Coût réel ≈ **24 Ko** au total (une page
  de table et deux pages d'index), soit 0,005 % du quota, stable pendant des années. Le contenu du
  bilan reste dans le fichier. La garde de purge lit cette table : une requête, dans le même
  `effective_cutoff` que la garde de gel (§4).
- **Snapshots** : les 17 snapshots actuels (26 Mo) font **5,7 Mo en `tar.gz`**. Le site ne lit que
  le snapshot du jour et ceux de `[D − 13, D]`, et les vidéos (`motion/`) lisent au plus 14 jours.
  Le déplacement au-delà de 14 jours (D140 (3)) ne retire donc rien à aucun lecteur. Les pages de
  saison passée lisent `series-AAAA-MM.json`, qui reste dans git (D140 (4)). Ce fichier pèse
  **7,9 Mo**, et non ≈ 1 Mo comme l'écrivent Q62 et ARCHITECTURE §11.1.

## 1. Données et méthode

| Source | Contenu | Usage dans l'étude |
|---|---|---|
| Releases `archive-2026-11` (164 assets, 185,7 Mo) et `archive-2026-12` (52 assets, 59,0 Mo au 05/12, passages `run-165` à `run-216`), listées par `gh api repos/…/releases` | archives M16 : `meta`, pages de classement, JSON des combats **nouveaux**, manifestes par joueur | rejeu complet, mesures de durée, de mémoire et de contenu |
| `data/site/series-2026-11.json` (calculé le 05/12 à 03:51, `until` = 04/12) | copie de `card_daily_totals` et `card_daily_stats` de la saison | référence de comparaison du rejeu (`sides_raw` entier, `decks` pondéré) |
| `data/snapshots/*.json` (17 fichiers, du 18/11 au 04/12) | snapshots quotidiens | taille du `tar.gz` |

Les assets ont été téléchargés une seule fois, avant la consigne de limiter les téléchargements :
216 fichiers, 244 637 038 octets, égal à la somme des tailles annoncées par l'API, en 16 s. Ils sont
dans un dossier du scratchpad réservé aux données non fiables et ont été lus uniquement avec
`python -I`. Les relances de l'étude n'ont rien retéléchargé. Les scripts de mesure (rejeu léger,
rejeu à l'instant de gel, prototype du bilan) sont dans le scratchpad de la session : le lot ne permet
de créer qu'un seul fichier. Ils réutilisent `tracker.collect.load_archive`, `replay_fetch`,
`_run_ranks`, `tracker.normalize.normalize_battle` et `tracker.analyze.compute_daily` /
`daily_rows`. La tâche T63 propose de les verser dans `docs/etudes/scripts/`.

Machine de mesure : 4 vCPU, 15 Go, Python 3.13. Le runner `ubuntu-latest` d'un dépôt public a aussi
4 vCPU et 16 Go. On compte ×1 à ×1,5 sur les durées.

**Limites** : pas d'accès à Supabase (aucune taille de table mesurée, §5) ; clone superficiel
(`git rev-parse --is-shallow-repository` = `true`), donc pas de mesure de la croissance de git ; les
heures de gel par jour sont **reconstituées** (§2.3), et non lues dans `card_daily_totals.computed_at` ;
les passages du 05/12 06:18 au 10/12 02:17 n'existent pas encore et sont extrapolés.

## 2. Q57 — Rejeu d'une saison

### 2.1 Bornes : deux releases, passages filtrés par `started_at`

- Saison `2026-11` : du 2026-11-02 08:00 au 2026-12-07 08:00 (M49, 36 jours). Fenêtre de rejeu de
  M50 : passages démarrés du 2026-11-02 00:00 au dernier démarré avant le 2026-12-10 03:50, soit
  celui de 02:17. Le premier passage du MVP est `run-1-20261117T104538Z` (8,8 Mo : il contient tout
  le fond des logs). Aucun passage n'existe avant le 17/11.
- Les assets portent l'horodatage dans leur nom (`run-<run_id>-<AAAAMMJJTHHMMSSZ>.jsonl.gz`). On
  peut donc les filtrer **avant** de les télécharger, sans ouvrir `meta`. Le `started_at` de `meta`
  reste la référence et sert de contrôle.
- Release `archive-2026-12` : elle ne sert au bilan de novembre que jusqu'au 10/12 02:17. Elle
  contiendra ≈ 372 assets à la fin du mois. Le filtre par nom évite d'en télécharger 300 de trop.
- Quels combats garder : ceux dont le jour UTC est ≤ `d_R'` (07/12), car le poids M30 du jour du
  reset se calcule sur ses deux saisons. Ceux du 07/12 après 08:00 servent au poids, pas au bilan.
  Le reste (après le 07/12) est jeté à la lecture : la mémoire reste bornée.

### 2.2 Mesures

| Mesure | 12 passages (17–18/11) | 216 passages (17/11 → 05/12 06:18) | Novembre complet (extrapolé, ≈ 274 passages) |
|---|---|---|---|
| Octets compressés | ≈ 21 Mo | **244,6 Mo** | ≈ 310 Mo |
| Combats uniques (toutes dates) | — | **395 125** | ≈ 455 000 (dont ≈ 60 000 de décembre, jetés) |
| Observations (manifestes) | — | 5 159 450 | ≈ 6,5 M |
| Lecture et reconstitution | — | **168 à 204 s** (médiane 0,85 s par archive, au plus 5,3 s pour `run-1`) | ≈ 215–260 s |
| `compute_daily` + `daily_rows` (comptes cartes, toute la saison) | — | 23 s | ≈ 25 s |
| Prototype du bilan (decks, archétypes, paires, après la reconstitution) | — | 13 s | ≈ 15 s |
| Mémoire maximale (RSS) | 0,46 Go | **0,92 Go** | ≈ 1,2 Go |
| `collect --replay` sur `FileStorage` | 24 passages : **2 min 11 s**, 5–7,5 s par passage dès 57 000 combats, 43 Mo de fichiers | non lancé (extrapolé à ≈ 1–2 h, voir §2.4) | — |

**Où le lancer (Q57).** Un workflow manuel `season-archive.yml` (`workflow_dispatch`), sur
`ubuntu-latest` : ≈ 30 s de téléchargement, ≈ 1 min d'installation, ≈ 4 à 7 min de rejeu et de
calcul. Avec `timeout-minutes: 30`, la marge est de ×4. Le poste local n'est pas utile. Une saison
pleine de 35 jours (≈ 420 passages, ≈ 700 000 combats) coûterait ≈ ×1,8 : ≈ 8 à 12 min, ≈ 2 Go.
Les minutes sont gratuites (dépôt public) et le budget `ACTIONS_MINUTES_MONTHLY_BUDGET` n'est pas
touché.

### 2.3 Fidélité : le rejeu retrouve exactement les agrégats publiés

**Comparaison 1, rejeu jusqu'au dernier passage disponible** (05/12 06:18), comparé aux lignes
publiées le 05/12 :

| Segment | `sides_raw` du rejeu sur la saison | publié | écart |
|---|---|---|---|
| Top 100 | 41 487 | 41 464 | +0,055 % |
| Top 500 | 266 007 | 265 843 | +0,062 % |
| Top 1000 | 649 736 | 647 335 | +0,371 % |

Écart des `decks` pondérés, jour par jour (90 lignes jour × segment, avant le 04/12) : **11 lignes
au-dessus de 1 %**. Les plus forts écarts :

| Jour, segment | `decks` en base | écart du rejeu |
|---|---|---|
| 03/11, Top 1000 | 18 | +5,6 % |
| 12/11, Top 1000 | 453 | +4,6 % |
| **28/11, Top 1000** | **8 253** | **+3,7 %** (+439 côtés bruts) |
| 27/11, Top 1000 | 8 642 | +2,7 % |
| 25/11 et 26/11, Top 1000 | ≈ 10 000 | +1,2 % |

**Comparaison 2, rejeu arrêté au 01/12 03:50** (166 passages), soit l'heure de l'analyse qui a
recalculé le 28/11 pour la dernière fois : la ligne du 28/11 devient **exacte**. L'écart vient donc
entièrement de combats (ou de rangs) arrivés **après le gel du jour** (M41). Ce cas est prévu par
M59 (4), mais son ampleur dépasse 1 %.

**Comparaison 3, rejeu « à l'instant de gel »** : une observation d'un combat du jour `d` n'est
prise que si son passage a démarré avant `gel(d) = max(d + 3 j 03:50, 2026-11-19T22:04:37Z)`. La
seconde heure est celle du recalcul complet de la saison lors de la bascule D108 (`computed_at` du
snapshot du 18/11). Résultat : **90 lignes jour × segment sur 90 identiques** (`sides_raw` égal,
`|Δ decks| < 10⁻⁶`) du 02/11 au 02/12. Le rejeu léger reproduit donc la base, pondération M30
comprise, sans passer par `_run_pass`.

Pourquoi ça marche sans refaire la déduplication tolérante : l'archive écrit chaque combat nouveau
sous son `battle_id` **rattaché** (M11). Les manifestes donnent ensuite, pour chaque passage et chaque
joueur, les ids observés et le rang du passage, ce qui permet de rejouer le `COALESCE` des rangs
(M10). 18 110 observations (0,35 %) ont un id strict différent de l'id rattaché (fusion à ±2 s). Le
rejeu léger les ignore, sans effet mesurable (comparaison 3). La version codée les rattachera avec
`collect._shifted_ids`, comme le fait `process_archive`.

### 2.4 Pipeline de rejeu proposé

Module `tracker/season_replay.py`, sans réseau ni stockage :

1. `select_archives(paths, season_id, last_run)` : fichiers de `[date(debut(s)) 00:00 ; last_run]`
   d'après le nom, contrôlés ensuite par `meta.started_at`, triés par (`started_at`, `run_id`).
2. Pour chaque archive, **une à la fois** (on n'appelle pas `find_archives`, qui charge tout) :
   `load_archive` → `replay_fetch` → `_run_ranks`. Ensuite, pour chaque `battle_id` des manifestes :
   ligne depuis le JSON archivé (`_pick_source`), sinon observation d'un combat déjà accumulé
   (`_observed`) ; fusion M10 (première version gardée, `seen_by_*` OR, `rank_*` COALESCE).
3. **Horloge du passage** (M50, D140 (2)) : une observation dont `battle_time < C` est écartée, où
   `C = config.season_purge_cutoff(meta.started_at)` est la coupure calendaire de l'époque, comme
   `skip_before_cutoff`. Pour novembre, cela ne change rien : aucune purge n'a eu lieu dans la
   fenêtre. La garde de gel n'est pas rejouée. Une purge différée à l'époque se voit dans
   `collection_runs.notes.retention.deferred` (jamais purgée) : le rejeu la signale par un
   `::warning::`.
4. Sortie : la liste des `BattleRow` de la saison (jours ≤ `d_R'`), avec pour chaque observation son
   `started_at`. Cela permet aussi le rejeu à l'instant de gel (§3.4).

`collect --replay` garde son rôle (reconstruire une base, T17). Deux corrections lui sont proposées
à part, car elles ne bloquent pas le bilan : l'horloge `now = run.started_at` au lieu de `_utcnow`
(même risque que plus haut) et le chargement paresseux des archives.

**Modification proposée de la règle d'ARCHITECTURE §5.2** (puce « Rejeu », non écrite, D140 (2)) :

> **Rejeu** : un rejeu ne purge jamais. Chaque passage rejoué prend pour horloge son propre
> `started_at` (`meta.started_at` de l'archive) : la coupure appliquée aux observations est la
> coupure calendaire M27 de l'époque du passage, `season_purge_cutoff(started_at)`, et non celle du
> jour du rejeu. La garde de gel et la garde de bilan ne sont pas rejouées ; une purge différée à
> l'époque (`notes.retention.deferred` du passage d'origine) est signalée. S'applique à
> `collect --replay` et au rejeu de saison (`tracker.season_replay`).

## 3. Q56 — Contenu calculable, format, taille

### 3.1 D'où vient chaque bloc

`card_daily_*` (jamais purgées) donnent par jour les comptes pondérés par carte et par segment. Elles
ne suffisent pas au bilan de M50, qui veut les combats de la saison tels qu'après `last_run`, donc
avec les arrivées tardives. Elles ne servent que de contrôle (M59 (4)).

| Bloc (spec) | Calculable depuis `card_daily_*` | Exige les combats (`battles` ou rejeu) |
|---|---|---|
| M49 jours, validité | oui (`card_daily_totals.decks`, `quality_daily`) | — |
| M51 cartes × segment (sommes de saison, Wilson, `ref_c`, `wr_rel`) | **oui**, mais figées au gel de chaque jour | oui, version M50 (après `last_run`) |
| M51 `days_present` | oui | — |
| M52 rangs, tendance (fenêtres de 7 jours) | oui (comme `usage_7` des séries) | — |
| M53 decks (Σw, **joueurs distincts**, winrate par deck) | non (aucune table de decks) | **oui** |
| M54 archétypes, M55 familles, M56 paires (`players_AB`) | non | **oui** |
| M57 `battles`, `sides_raw`, `decks`, `ref_wr`, `unranked_share` | oui | — |
| M57 `players`, `decks_distinct`, `deck_diversity`, `top10_deck_share`, `elixir_avg` | non (joueurs et decks distincts) | **oui** |
| M57 `card_diversity` | oui | — |

Conclusion : le bilan se calcule **en entier** depuis les combats (M50). Le calcul de cartes reprend
`analyze.compute_daily` et `daily_rows`, puis M35 sur toute la saison, sans les jours invalides. Les
blocs de decks reprennent `analyze.side_weights` (poids exacts en `Fraction`, sommes regroupées par
valeur de `n` comme dans `compute_daily`, arrondi unique à 6 décimales, M33).

### 3.2 Effectifs mesurés (novembre, 17/11 → 05/12, jours invalides non retirés)

| Segment | côtés pondérés | joueurs distincts | decks distincts | decks publiables (≥ 5 joueurs et ≥ 30 app.) | dont ≥ 100 parties | ≥ 400 | pivots M54 (Top 1000) | archétypes publiables | couverture archétypes | paires M56 retenues (5 par carte) | 1 / Σp² (decks) | deck le plus joué |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Top 100 | 13 365 | 477 | 935 | **51** | 25 | 4 | — | 39 | 89,7 % | 475 | 48,7 | 8,6 % |
| Top 500 | 71 388 | 1 776 | 4 566 | **175** | 115 | 29 | — | 77 | 82,4 % | 595 | 90,4 | 5,6 % |
| Top 1000 | 199 801 | 3 399 | 10 326 | **365** | 222 | 78 | **78** | **78** | 78,7 % | 605 | 123,2 | 4,4 % |

Le seuil de 5 joueurs écarte 9 800 decks du Top 1000 (95 %). Les decks publiés font 75 % des côtés
(DECKS_TECHNIQUE §2.7 l'avait prévu). Les plafonds `SEASON_DECKS_MAX = 150` et
`SEASON_ARCHETYPES_MAX = 60` **sont atteints** en Top 1000 et en Top 500.

### 3.3 Taille du fichier : prototype

Le prototype écrit les blocs de M60 avec les noms de champs de la spec, les vrais effectifs du
§3.2, les plafonds de la spec et des nombres à 6 décimales. Les valeurs de winrate et
d'intervalle sont factices : elles n'ont pas été calculées, mais leur longueur est réaliste. JSON
compact, clés en clair.

| Bloc | Entrées | Octets | Par entrée |
|---|---|---|---|
| `cards` (M51 + M52, tendance chiffrée pour ≈ 1/2 des cartes) | 369 (123 + 123 + 123) | 273 883 | 742 o |
| `pairs` (M56) | 1 675 | 217 946 | 130 o |
| `decks` (M53) | 351 (150 + 150 + 51) + `other_decks` | 159 849 | 455 o |
| `archetypes` (M54, noyau 6 et flexibles 4) | 159 (60 + 60 + 39) | 127 190 | 800 o |
| référentiel des cartes (id, nom, icône `medium`, élixir) | 123 | 18 798 | 153 o |
| `global`, `win_conditions`, `comparability`, `season`, `validation` | — | ≈ 6 000 | — |
| **Total** | | **803 538** (gzip : 178 237) | |
| `vs_previous` (absent pour novembre ; estimé pour décembre) | ≈ 369 cartes + archétypes + global | ≈ +60 000 | ≈ 130 o par carte |

Plafond théorique (cartes nouvelles, Top 100 au plafond de decks, 5 paires pour toutes les cartes) :
≈ 0,87–0,95 Mo. **Recommandation Q56** : garder les plafonds de la spec (150 / 60 / 5), mais porter
`SEASON_SUMMARY_MAX_BYTES` à **1 500 000**, sans changer de forme. Sinon, garder 1 Mo et passer
`SEASON_PAIRS_PER_CARD` à 3 (−87 Ko). Le fichier reste < 0,2 Mo en gzip et grossit git de < 2 Mo par
an. Le dépassement n'est pas tronqué : le bilan n'est alors pas validé, ce qui retarde la purge. Une
marge de 13 % sur une saison de 21 jours est trop juste pour une saison de 35.

Gains possibles sans perte d'information, à décider par le game-designer : ne pas répéter `decks`
(total du segment) dans chaque carte (≈ −8 Ko), écrire `usage_ci` et les autres intervalles en
`[bas, haut]` sans clé (déjà le cas dans le prototype).

### 3.4 Schéma proposé `season_summary/1` (forme physique, M60)

```text
{ "schema": "season_summary/1", "season_id": "2026-11", "computed_at": "…Z", "content_sha256": "…",
  "season":        { debut, fin, days_total, days_with_data, days_valid, first_data_day, last_data_day,
                     coverage, invalid_days_with_data: [..], no_data_ranges: [[du, au], ..], publishable },
  "comparability": { card_stats_method, config_hash, git_sha, inputs: { source, last_run_id,
                     last_run_started_at, first_run_started_at, runs_read }, keys: { <SEASON_COMPARABILITY_KEYS> },
                     season_archetype_method, archetype_params: {..}, catalog_sha256, win_conditions_sha256 },
  "validation":    { checks: { schema, last_run, invariants, daily_gap, privacy }, max_daily_decks_gap,
                     max_daily_decks_gap_at_freeze },
  "card_ref":      [ { id, name, icon, elixirCost } ],                   // trié par id
  "global":        { "100": {..}, "500": {..}, "1000": {..}, "battles_season": n },
  "cards":         { "<seg>": [ { card_id, days_present, appearances, usage, usage_ci, games_wr, winrate, …,
                                  rank_start, rank_start_day, rank_end, …, trend_status, trend? } ] },
  "decks":         { "<seg>": { items: [ { deck_hash: "…", card_ids: [8], … } ], other_decks: { count, appearances } } },
  "archetypes":    { "<seg>": { items: [..], other: {..}, none: {..} } },
  "win_conditions":{ "<seg>": { families: {..}, partition: {..} } },
  "pairs":         { "<seg>": [ { a, b, n_a, n_ab, p_b_given_a, p_ci, lift } ] },
  "vs_previous":   null | { previous_season_id, comparable, reasons, warnings, cards: {..}, global: {..}, … } }
```

- Clés triées à l'écriture (`sort_keys`), listes dans l'ordre de la spec. L'empreinte se calcule
  sur le JSON canonique sans `computed_at`, `inputs.source` ni `content_sha256`, ce dernier étant
  écrit après coup. Écriture `write_json_if_changed`, comme les snapshots.
- Schéma JSON versionné `docs/season_summary.schema.json`, sur le modèle de
  `docs/snapshot.schema.json`. Il sert au contrôle (1) de M59 et aux tests du site.
- Champs à `null` sous les seuils (P3). Les `deck_hash` et `archetype_id` sont des chaînes (M53).

## 4. Garde de purge (M59) et témoin `season_summary` (Q63)

### 4.1 Où mettre le marqueur « bilan validé »

| Marqueur | Lecture par `tracker.retention` (étape de `collect.yml`) | Verdict |
|---|---|---|
| **Table `season_summary`** | une requête par clé primaire, dans le stockage déjà ouvert ; testable sur `FileStorage` (tests de contrat) | **retenu** (hypothèse Q63) |
| Fichier `data/seasons/AAAA-MM.json` dans git | dépend du commit extrait par le job de collecte (un push de `site-data` peut arriver pendant le passage) ; aucune trace en base ; un fichier présent n'est pas forcément validé | écarté |
| Asset de release | appel API et jeton dans l'étape de purge ; latence et quota d'API dans un job toutes les 2 h | écarté |

### 4.2 Migration 5 (proposée)

```sql
create table public.season_summary (
  season_id      text primary key check (season_id ~ '^[0-9]{4}-(0[1-9]|1[0-2])$'),
  schema         text        not null,
  content_sha256 text        not null check (content_sha256 ~ '^[0-9a-f]{64}$'),
  bytes          integer     not null check (bytes > 0),
  source         text        not null check (source in ('db', 'archive_replay')),
  last_run_id    bigint      not null,          -- run_id d'origine (le rejeu ne crée pas de passage)
  validated_at   timestamptz not null,
  git_commit     text        not null check (git_commit ~ '^[0-9a-f]{40}$')
);
alter table public.season_summary enable row level security;  -- aucune politique : anon ne lit rien
```

Pas de clé étrangère vers `collection_runs` : on garde la ligne même si le passage est rejoué dans
une autre base. Remplacer un bilan (décision `D…`) se fait par un `upsert`. Interface `Storage` :
`get_season_summary(season_id) -> dict | None` et `upsert_season_summary(row)`, dans les deux
stockages et dans les tests de contrat.

### 4.3 Intégration à `season_cutoff` sans casser les deux gardes existantes

- `resolve(now, previous_has_totals, current_last_day, previous_has_summary)` (partie pure) : on
  calcule d'abord la **garde de gel**, telle quelle. Si elle ne diffère pas la purge, que
  `C_cal = debut(s)`, que `season_id(s − 1) ≥ SEASON_SUMMARY_GUARD_FROM` (comparaison de chaînes
  `AAAA-MM`) et que `previous_has_summary` est faux, alors `C = debut(s − 1)`. `Cutoff` gagne un champ
  `reason ∈ {None, "freeze", "season_summary"}`, et `deferred` vaut `reason is not None`.
- `effective_cutoff` ne lit `season_summary` que pendant la période où il lit déjà
  `card_totals_last_day` (C_cal = début de la saison en cours) : aucune lecture le reste du mois.
- `tracker.retention` : `notes.retention.deferred = cutoff.reason`. `already_done` compare aussi la
  raison : un report « freeze » levé puis aussitôt suivi d'un report « season_summary » le même jour
  est tracé deux fois. Le `::warning::` à chaque passage nomme la garde.
- **Garde P1 `archive_ref`** : elle reste dans `purge_before` (suppression conditionnelle et
  `kept_no_archive`), indépendante de la coupure. Elle n'est pas touchée.
- Effets de bord, à écrire dans la spec ou l'architecture : pendant un report « season_summary »,
  `pending_reset_day` reste actif. `analyze` recalcule donc `d_R … D` (comme pendant un report
  « freeze », sans danger), `quality` ne fige pas le jour du reset, et `collect` accepte encore des
  combats tardifs de `s − 1`. Ce n'est pas gênant : le bilan est figé sur `last_run`.
- **Novembre** : `SEASON_SUMMARY_GUARD_FROM = "2026-12"`, donc la purge du 10/12 à 08:17 a lieu
  comme prévu, avec ou sans code de v0.2.1 déployé. Son témoin est écrit après le rejeu validé
  (`source = "archive_replay"`).
- **Première saison gardée (2026-12)** : 28 jours, purge prévue le 2027-01-07 à 08:17. Pic estimé à
  31 jours ≈ 266 Mo (53 %, GDD §5.2). Un report a donc ≈ (350 − 266) / 7,94 ≈ **10 jours** de marge
  avant 70 %, contre 3,5 jours pour une saison de 35 jours. Il faut livrer la garde, le calcul
  `source = "db"` (ou le rejeu automatique, §6) et le témoin **avant le 2027-01-07 03:50**.

### 4.4 Validation (M59), contrôle (4) mesuré

Sur les mesures du §2.3, le contrôle (4) tel qu'écrit (`|decks(bilan) − decks(base)| ≤ 1 %`)
**refuse le bilan de novembre**. Je propose (écart E1, §9) :

- **(4a) bloquant** : bilan recalculé **à l'instant de gel** de chaque jour, comparé aux lignes
  `card_daily_totals` de même méthode, à la tolérance M33 (3) (égalité mesurée : 90 lignes sur 90).
  `gel(d)` = `card_daily_totals.computed_at` de la ligne `(s, d, segment)`, lu en base (jamais
  purgé). En rejeu, il suffit de garder pour chaque observation le `started_at` de son passage. En
  source `db`, l'heure d'arrivée d'un combat se lit par `first_run_id`, mais pas celle d'un rang
  rempli plus tard : il faut y garder une tolérance (1 %), à mesurer sur décembre.
- **(4b) informatif** : l'écart entre l'état final et l'état figé (`max_daily_decks_gap`, 3,7 % ici)
  est écrit dans `validation` et rapporté, sans bloquer.

## 5. Quota Supabase

| Option | Coût mesuré ou calculé | Commentaire |
|---|---|---|
| **Témoin seul** (Q63) | ≈ 0,3 Ko par ligne ; plancher Postgres : 1 page de table (8 Ko) + index de clé primaire (méta + feuille, 16 Ko) = **≈ 24 Ko**, stable pendant ≈ 25 saisons par page | **retenu** ; 0,005 % du quota |
| Bilan complet en `jsonb` | 0,80 Mo de JSON, compressé par TOAST (pglz, moins efficace que gzip qui donne 178 Ko) : ≈ 0,25–0,35 Mo par saison, **≈ 3–4 Mo par an (≈ 0,7 pt)** | inutile : le fichier versionné est la source, et le site ne lit pas la base (§11.1) |
| Report de purge par la garde | ≈ 7,94 Mo, soit ≈ 1,6 pt par jour (GDD §5.2) | c'est le vrai risque de quota de v0.2.1 |

**Mesurer `pg_total_relation_size` par table** (je n'ai pas accès à la base) : un workflow manuel
`db-size.yml` (`workflow_dispatch`, garde `main`, `permissions: contents: read`, secret
`SUPABASE_DB_URL` exposé à une seule étape). Il lance la requête suivante avec `psql`, déjà
présent sur `ubuntu-latest` (ou par un `python -m tracker.dbsize` qui passe par psycopg), et écrit
le tableau dans `$GITHUB_STEP_SUMMARY`, sans commit :

```sql
select c.relname,
       pg_total_relation_size(c.oid) as total_bytes,
       pg_relation_size(c.oid)       as heap_bytes,
       pg_indexes_size(c.oid)        as index_bytes,
       pg_total_relation_size(c.oid) - pg_relation_size(c.oid) - pg_indexes_size(c.oid) as toast_bytes,
       c.reltuples::bigint           as approx_rows
from pg_class c join pg_namespace n on n.oid = c.relnamespace
where n.nspname = 'public' and c.relkind = 'r'
order by total_bytes desc;
select pg_database_size(current_database()) as db_bytes;
```

Le total suit déjà M25 (`collection_runs.db_size_bytes` à chaque passage). Le tableau par table sert
à confirmer `S_jour` (343 o par combat, `player_rankings`) et l'effet réel du creux après la purge du
10/12 : à lancer le 09/12 et le 11/12. Il répond aussi à Q14 (classements gardés 7 jours).

## 6. Pipeline et workflows proposés

| Élément | Rôle |
|---|---|
| `tracker/season_replay.py` | rejeu en flux (§2.4) → `BattleRow` + heures d'observation |
| `tracker/season_summary.py` | calcul pur M49–M58 à partir de `BattleRow`, `quality_daily`, `card_daily_totals`, `catalog.json`, `win_conditions.json`, config ; puis validation M59 (1)–(5) ; écriture `data/seasons/AAAA-MM.json` ; CLI `--source db|archive_replay --season AAAA-MM [--archives DIR] [--last-run ISO] --root . [--dry-run]` |
| `.github/workflows/season-archive.yml` (nouveau) | `workflow_dispatch` (entrées `season_id`, `last_run` facultatif, `dry_run` = true par défaut), garde `main`, `concurrency: site-data`, `timeout-minutes: 30`. Étapes : liste des assets des deux releases par `gh api`, téléchargement filtré par nom, `tracker.season_summary --source archive_replay` (lecture de `quality_daily`, `card_daily_totals` et `collection_runs` en base), commit et push de `data/seasons/` (jusqu'à trois `pull --rebase`), écriture du témoin, résumé du job (taille, durée, décomptes : critères Q56/Q57). Sert à novembre et aux corrections décidées par `D…`. |
| `site-data.yml` (modifié) | 2e job `season-summary`, `needs: publish`, son propre `timeout-minutes: 30`. Il tourne seulement si la garde de gel vient d'être levée et que `s − 1` n'a pas de témoin (sortie de l'étape `analyze`). Un échec n'empêche pas la publication du jour. Hypothèse spec : `source = "db"`. Alternative plus simple (Q64 proposée, §10) : le **même rejeu** que `season-archive.yml`, un seul chemin de code, sans egress Supabase (lecture de `battles` ≈ 140–250 Mo une fois par saison sinon). 3e job `snapshots-archive` (§7). |
| `tracker/season_cutoff.py`, `tracker/retention.py` | garde « season_summary » (§4.3) |
| `supabase/migrations/2026121…_season_summary.sql` | migration 5 (§4.2), appliquée par l'humain dans le SQL Editor comme la migration 4 |

Calendrier pour novembre : purge le 10/12 à 08:17 (inchangée). `season-archive.yml` peut tourner dès
le 10/12 à 03:00 (le passage de 02:17 est alors archivé) : `last_run` = `run` de 02:17 du 10/12,
celui que la spec retient. Aucune contrainte avant la purge : l'archive est immuable.

## 7. Snapshots d'une saison close

**Ce que lisent les consommateurs aujourd'hui**

| Lecteur | Fichiers lus | Effet du déplacement au-delà de `D − 13` |
|---|---|---|
| Site, toutes pages (`data.ts::loadSnapshot`) | dernier snapshot | aucun |
| Site, historique S3 (`signalHistory`, `historyNoData`) | snapshots de `[D − 13, D]` de même méthode (mais `snapshotFiles` **lit et parse tous** les fichiers du dossier) | aucun « Pas de données » (D140 (3)) ; build plus rapide (≈ 1,5 Mo parsés par fichier) |
| Site, pages de saison passée `/cartes/{id}/saison/{s}` | `data/site/series-{s}.json` seulement | aucun (les séries restent, D140 (4)) |
| Site, future page « Saisons » et comparaison S3 (J21, J32–J34) | `data/seasons/*.json` | à construire |
| `motion/top10/jour.py`, `labo/weekend.py`, `bourse/semaine.py`, `docteur/diagnostic.py` | snapshots du jour, de la veille, de la semaine, des 14 derniers jours | aucun (≤ 14 jours) |
| `tracker.analyze` | régénère les snapshots de la **saison en cours** (changement de méthode) | aucun |

**Ce que le site devra lire à la place** : rien de nouveau pour les fonctions existantes. Les besoins
J21 et J32–J34 se servent de `data/seasons/AAAA-MM.json` (chargement à ajouter dans `data.ts`,
`seasonSummaries(dir)` sur le modèle de `seriesSeasons`). Je propose aussi, sans que ce soit
nécessaire, que `historySnapshots` ne lise que les fichiers dont le nom tombe dans `[D − 13, D]`.

**Mécanique** (job `snapshots-archive` de `site-data.yml`, conditions de M60) : `tar` déterministe
(`--sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner`, puis `gzip -n`), pour que deux
exécutions donnent le même SHA-256. `gh release upload archive-{s} snapshots-{s}.tar.gz` **sans
`--clobber`**. Si l'asset existe déjà avec le même SHA-256, on passe à la suite ; s'il existe avec un
autre SHA-256, `::error::` et rien n'est retiré. Relecture par `gh api …/releases/assets/{id}`
(taille), téléchargement et comparaison du SHA-256, puis `git rm` et commit. Taille mesurée :
17 snapshots → **5,7 Mo** (≈ 0,33 Mo par jour). Novembre (19 snapshots, du 18/11 au 06/12) :
≈ 6,4 Mo. Le dépôt n'est pas allégé (les fichiers restent dans l'historique git, M60) ; seuls la
copie de travail et le build le sont. Exemple de la spec : déplacement par l'exécution du 21/12 à
03:50.

## 8. Tâches proposées (non écrites dans `TASKS.md`)

Numérotation à partir de T60 (le dernier numéro est T59).

| Tâche | Mécaniques | Contenu | Critère de fin |
|---|---|---|---|
| T60 | M50 | `tracker/season_replay.py` (rejeu en flux, horloge du passage, rattachement des ids stricts) + correction de l'horloge de `collect --replay` | tests : rejeu après une purge simulée → aucune observation de la saison écartée ; sur données réelles, le rejeu à l'instant de gel égale `series-2026-11.json` (90/90) |
| T61 | M49, M51, M52, M57 | `season_summary.py` partie cartes et méta global, sommes exactes (`Fraction`), exclusion des jours invalides | exemples §10 bis.5 (bornes, rangs, pic, tendances, diversité, élixir) exacts à 6 décimales ; déterminisme sur combats permutés |
| T62 | M53–M56 | decks, archétypes `season_pivot_v1`, familles (`data/cards/win_conditions.json`, Q58), paires | exemples §10 bis.5 (seuil de deck, archétypes, familles, paire) ; aucune entité sous seuil |
| T63 | M58, M59, M60 | `comparability`, `vs_previous`, validation (1)–(5) avec (4a/4b), schéma `docs/season_summary.schema.json`, empreinte ; versement des scripts de mesure de L101 dans `docs/etudes/scripts/` | critères « Validation » et « Comparabilité » de §10 bis.7 |
| T64 | M59 | migration 5 `season_summary`, interface `Storage` (deux stockages), tests de contrat | migration relue, appliquée par l'humain ; tests de contrat verts |
| T65 | M27, M59 | garde « season_summary » dans `season_cutoff` / `retention` | critère « Garde » de §10 bis.7, tests de gel existants inchangés |
| T66 | M50, M59 | `season-archive.yml` ; bilan de novembre par rejeu après le 10/12 | `data/seasons/2026-11.json` validé sur `main`, témoin écrit ; taille, décomptes et durée rapportés (Q56, Q57) |
| T67 | M59 | job `season-summary` de `site-data.yml` (source `db` ou rejeu, selon la réponse à Q64) | répétition sur stockage simulé ; prêt **avant le 2027-01-07** |
| T68 | M60 | job `snapshots-archive` | critère « Snapshots » de §10 bis.7 ; novembre déplacé le 21/12 |
| T69 | J21, J32–J34 | site : chargement des bilans, page « Saisons », comparaison sur S3, H3 (ui-designer pour la forme) | build sans Supabase ; textes B1–B6 et H3 mot pour mot |
| T70 | — | `db-size.yml` (mesure par table) | tableau dans le résumé du job, lancé le 09/12 et le 11/12 |

Ordre critique : T60 → T61 → T62 → T63 → T66 (novembre), en parallèle de T64 → T65 → T67, à
livrer avant le 2027-01-07. T70 peut partir tout de suite (avant la purge du 10/12).

**Risques**

| Risque | Gravité | Parade |
|---|---|---|
| Garde déployée mais bilan en échec en janvier → report de purge | moyenne | ≈ 10 jours de marge (saison de 28 jours, §4.3) ; job de réessai quotidien ; rejeu manuel possible |
| Contrôle (4) à 1 % sur l'état final : rejet systématique | **haute** (mesuré) | (4a) à l'instant de gel, (4b) informatif (E1) |
| `collect --replay` lancé après le 10/12 sur novembre : base vide sans erreur | haute | horloge du passage (T60) ; test |
| Taille > 1 Mo sur une saison de 35 jours | moyenne | 1,5 Mo ou 3 paires par carte (Q56) |
| Ids stricts ≠ rattachés (0,35 % des observations) mal traités | faible | `_shifted_ids`, test sur un passage à fusion tolérante |
| Release supprimée ou asset corrompu | faible | archive « gardée indéfiniment » (D139) ; SHA-256 des archives lues dans `comparability.inputs` (proposition) |
| Report de gel ancien non rejoué | faible | coupure calendaire + avertissement lu dans `notes.retention` |
| Déplacement de snapshots qui casse S3 ou les vidéos | faible | règle des 14 jours (D140 (3)), contrôle `historyNoData` avant et après |

**Alternatives écartées**

- `collect --replay` sur `FileStorage` : ≈ 1 à 2 h extrapolées, chaque méthode réécrit tout
  `battles.json` (≈ 300 Mo en fin de saison), et `count_quasi_duplicates` parcourt toute la table à
  chaque passage. Inutile pour un calcul qui n'a besoin que des combats.
- `collect --replay` sur le Postgres du runner (comme la CI) : fidèle, mais lourd (schéma,
  migrations, ≈ 10–20 s par passage à estimer) et sans gain sur la comparaison 3 du §2.3. On le
  garde comme contre-épreuve possible du QA.
- Bilan dans la base (`jsonb`) : +0,7 pt de quota par an sans lecteur, alors que le site ne lit que
  des fichiers.
- Marqueur en fichier ou en release : §4.1.
- Snapshots déplacés dès la clôture : trou de 14 jours dans S3 (D140).
- Calcul du bilan depuis `card_daily_*` seules : pas de decks, de joueurs ni de diversité, et pas
  l'état M50.

## 9. Écarts / propositions GDD

| # | Mécanique | Ce que dit la spec v2.16 | Proposition | Pourquoi |
|---|---|---|---|---|
| E1 | M59 (4) | `|decks(bilan) − decks(base)| ≤ SEASON_DAILY_GAP_MAX (0,01) × decks(base)` pour chaque jour et segment, bloquant | (4a) **bloquant** : bilan recalculé à l'instant de gel de chaque jour (`card_daily_totals.computed_at`), égal à la base à la tolérance M33 ; (4b) **informatif** : écart final, publié dans `validation.max_daily_decks_gap` | mesuré : 11 lignes sur 90 au-dessus de 1 % (28/11 Top 1000 : +3,7 % sur 8 253 decks ; petits jours : +5,6 %), alors que le rejeu à l'instant de gel est exact (90/90). Tel qu'écrit, le contrôle refuse novembre |
| E2 | M49 « jour avec données », exemple « Saison partielle » | jour avec données = ligne Top 1000 `decks > 0` ; l'exemple prend « données à partir du 17/11, `days_with_data` = 21 » | réel : `decks > 0` dès le **03/11** (fond des logs du premier passage : 18 decks le 03/11), donc `days_with_data` ≈ 35 et B1 annoncerait « données du 03/11 au 07/12 ». Proposer : jour avec données = jour **valide** ou `decks ≥ USAGE_MIN_DECKS`, ou corriger l'exemple | B1 serait trompeur ; les jours du 03 au 17/11 sont invalides (pas de `quality_daily`) et déjà exclus des sommes |
| E3 | M60, Q56 | `SEASON_SUMMARY_MAX_BYTES = 1 000 000` [PROV], estimation 0,66 Mo | 1 500 000, ou `SEASON_PAIRS_PER_CARD = 3` | prototype : 0,80 Mo sur 21 jours, ≈ 0,87–0,95 Mo au plafond ; cartes ≈ 0,74 Ko par entrée (et non 0,6), paires ≈ 0,13 Ko (et non 0,09) |
| E4 | Q62, ARCHITECTURE §11.1 | `series-AAAA-MM.json` ≈ 1 Mo par saison | 7,9 Mo mesurés (1,3 Mo en gzip) ; garder dans git (D140 (4)) mais corriger le chiffre | fait mesuré |
| E5 | M50 / M59 « Quand » | bilan de `s − 1` calculé par `site-data.yml` en `source = "db"` | permettre `archive_replay` aussi dans le calcul automatique (un seul chemin de code, sans egress) ; le test « db = rejeu » reste pour le jour où `db` est codé | le rejeu prend ≈ 5 min ; les archives du passage de 02:17 sont publiées avant 03:50 |
| E6 | M50 « rejeu sur une base vide » | rejeu sur une base vide | rejeu **sans stockage** (accumulation en mémoire avec la sémantique M10), même résultat | `FileStorage` est trop lent à cette échelle (§2.2) ; l'équivalence est mesurée |

## 10. Questions pour le director

1. **E1** : accepter le contrôle (4) à l'instant de gel (bloquant) et l'écart final informatif ? Sans
   cela, le bilan de novembre ne peut pas être validé.
2. **Q56** : `SEASON_SUMMARY_MAX_BYTES = 1 500 000` ou `SEASON_PAIRS_PER_CARD = 3` ?
3. **Q64 (proposée)** : calcul automatique du bilan par le même rejeu que pour novembre (E5), ou
   source `db` comme écrit ? Dans le premier cas, une seule source à coder avant le 2027-01-07.
4. **E2** : définir « jour avec données » sur les jours valides, ou corriger l'exemple ?
5. **T70** : lancer la mesure par table (`db-size.yml`) avant la purge du 10/12 ? Elle fournit aussi
   les chiffres de Q14.
6. Faut-il écrire dans le bilan les SHA-256 des archives lues (traçabilité P2 du rejeu, ≈ 20 Ko) ?
