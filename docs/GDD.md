# Clash Royale Meta Tracker — Spécification fonctionnelle (ex-GDD)

> Propriétaire unique : **game-designer** (seul à modifier ce fichier).
> Garant de son application : **director**.
> Découle de `docs/studio/VISION.md` (piliers P1–P4, anti-objectifs) et couvre en détail les jalons **J0 — Faisabilité** et **MVP — Collecte fiable** de `docs/studio/ROADMAP.md`.
> Adaptation D1 : ce fichier tient lieu de GDD. Les « mécaniques » `M…` sont des **règles et métriques chiffrées**.
> Version : **1** — 2026-11-12

**Conventions**
- Les clés de configuration sont en `SCREAMING_SNAKE_CASE`. Leur emplacement (`tracker/config.py` ou `src/config`) est tranché par le game-architect. Toutes les valeurs ci-dessous sont des **valeurs de départ**.
- **[J0]** signale un point d'API ou un chiffre que l'on ne peut pas vérifier sans appel réel. Il est **à confirmer en J0** et doit être tranché dans `docs/qa/FAISABILITE.md`.
- Toutes les dates et heures sont en **UTC**. Le « jour » d'un combat est la date UTC de son `battleTime` (`DAY_BOUNDARY_TZ = "UTC"`).

---

## 1. Pitch
Un collecteur déterministe relève toutes les 6 h les combats Path of Legends du Top 1000 mondial, les déduplique, et stocke une ligne compacte par combat. Chaque passage mesure sa propre qualité. Le but est de constituer un historique **fiable, sans trou non signalé et sans doublon**, base de toutes les statistiques futures.

- **Type :** outil d'analyse de données (pas un jeu, D1).
- **Plateforme :** GitHub Actions (collecte), Supabase Postgres (stockage), archive brute hors base (D5, D6).
- **Public :** l'humain du projet. Aucune interface utilisateur avant v0.4.

## 2. Cycle de traitement (remplace la « boucle de gameplay »)
- **À chaque appel API :** requête limitée en débit, avec retries et backoff. Le résultat (succès, 404, erreur) est compté.
- **À chaque passage (toutes les 6 h) :** classement → battlelogs des joueurs classés → filtre Path of Legends 1v1 → normalisation → identifiant de combat → upsert idempotent → archive brute → métriques de qualité dans `collection_runs`.
- **Chaque jour :** agrégat de qualité quotidien (passages attendus et réalisés, couverture, trous probables, taille de la base, projection du quota).
- **Sur le jalon :** J0 mesure et tranche les points [J0]. Le MVP accumule 7 jours consécutifs vérifiés par le QA.

---

## 3. Sources de données

| Source | Usage | Détails connus | À confirmer en J0 |
|---|---|---|---|
| API officielle Clash Royale, via le proxy RoyaleAPI | Toutes les lectures | Base `https://proxy.royaleapi.dev/v1`, équivalente à `https://api.clashroyale.com/v1`. Jeton Bearer `CR_API_TOKEN` créé pour l'IP du proxy (Q5). | [J0] IP à autoriser sur developer.clashroyale.com. Le proxy accepte-t-il les appels depuis les runners GitHub ? Limites de débit du proxy et de la clé. |
| Classement Path of Legends global, saison courante | Population suivie (M1) | Pagination par curseur (`limit`, `after`) jusqu'au rang 1 000. | [J0] Chemin exact de l'endpoint (saison courante ou `{seasonId}`), identifiant `global` ou numérique de la location, `limit` maximal par page, champs renvoyés (`rank`, `tag`, `eloRating` ou équivalent). Comportement en début de saison (classement vide ou partiel). |
| `GET /players/{tag}/battlelog` (tag encodé `%23…`) | Combats | Renvoie les derniers combats du joueur, **tous modes confondus**, environ 25 à 30. | [J0] Nombre maximal d'entrées (`BATTLELOG_CAPACITY`). Valeur exacte de `type` pour Path of Legends. Format de `battleTime`. Champs des cartes : `id`, `level`, `maxLevel`, `evolutionLevel`, éventuel marqueur de héros. Présence et nom du champ de la tour (`supportCards`). Symétrie du combat entre les deux logs (même `battleTime`, couronnes inversées). |

Aucun autre endpoint n'est utilisé en J0 ni dans le MVP. L'API n'est jamais appelée par des outils de Claude (D4).

---

## 4. Règles (mécaniques M…)

### 4.1 Population et collecte

| ID | Règle | Pilier(s) | Jalon | Définition précise | Valeurs de départ (clé) |
|----|-------|-----------|-------|--------------------|-------------------------|
| M1 | Population suivie | P1, P3 | J0, MVP | À chaque passage, on lit le classement Path of Legends global de la saison courante, page par page, jusqu'au rang `RANKING_TARGET_SIZE`. Les joueurs visés sont **les joueurs de ce classement, à ce passage**. Si le classement n'a pas pu être lu après retries, le passage est `failed` (M21). S'il compte moins de `RANKING_MIN_SIZE` joueurs (début de saison), le passage est `degraded` et la couverture se calcule sur la taille réelle. | `RANKING_TARGET_SIZE = 1000` ; `RANKING_PAGE_SIZE = 1000` [J0] ; `RANKING_MIN_SIZE = 900` |
| M2 | Segments | P3 | MVP | Segments **emboîtés**, définis par le rang au passage : Top 100 = rangs 1–100, Top 500 = 1–500, Top 1000 = 1–1000. Le segment n'est pas stocké : il se déduit du rang (M10). | `SEGMENT_BOUNDS = [100, 500, 1000]` |
| M3 | Calendrier | P1, P4 | MVP | Cron GitHub Actions toutes les 6 h, à une minute décalée pour éviter la congestion des heures pleines. Un seul passage à la fois (groupe de concurrence du workflow). Lancement manuel possible (`workflow_dispatch`), marqué `trigger = manual`. La fréquence finale est fixée par J0 (§8). | `COLLECT_CRON = "17 */6 * * *"` ; `COLLECT_INTERVAL_H = 6` ; `COLLECT_RUNS_PER_DAY_MIN = 4` |
| M4 | Débit et concurrence | P1, P4 | J0, MVP | Les battlelogs sont lus en parallèle, avec un plafond global de requêtes par seconde (seau à jetons) partagé par toutes les tâches. Un passage fait environ 1 000 appels de battlelog et 1 à 10 appels de classement. Durée réseau attendue : 1 000 / 10 = 100 s. | `MAX_CONCURRENCY = 8` ; `MAX_REQUESTS_PER_SECOND = 10` [J0] ; `REQUEST_TIMEOUT_S = 10` |
| M5 | Retries et erreurs | P1 | J0, MVP | **429** : on attend `Retry-After` s'il est fourni, sinon backoff ; tout le débit est mis en pause `RATE_LIMIT_COOLDOWN_S`. **5xx, timeout, erreur réseau** : backoff exponentiel `base × 2^(n−1)`, plafonné, avec jitter de ±20 %. **404** (tag inconnu ou banni) : pas de retry, compté à part. **403** : clé ou IP refusée, le passage s'arrête immédiatement en `failed`. **Coupe-circuit** : si au moins `ABORT_ERROR_RATE` des `ABORT_MIN_CALLS` premiers appels échouent après retries, le passage s'arrête en `failed` (API indisponible). | `RETRY_MAX_ATTEMPTS = 4` (1 essai + 3 retries) ; `RETRY_BACKOFF_BASE_S = 2` ; `RETRY_BACKOFF_MAX_S = 30` ; `RETRY_JITTER = 0.2` ; `RATE_LIMIT_COOLDOWN_S = 10` ; `ABORT_ERROR_RATE = 0.5` ; `ABORT_MIN_CALLS = 50` |
| M6 | Plafond par joueur au calcul (Q4) | P1, P3 | MVP (clé seulement), appliqué en v0.2 | La collecte garde **tous** les combats retenus (M7). Le plafond « N combats les plus récents par joueur et par jour » ne s'applique **qu'au calcul** des statistiques. Il porte sur le joueur observé, en ordre décroissant de `battle_time`, par jour UTC. Pour le MVP, on mesure seulement la distribution des combats par joueur et par jour (M23), qui servira à fixer N. | `PER_PLAYER_DAILY_CAP = 10` ; `PER_PLAYER_DAILY_CAP_ENABLED = true` (lu par `analyze`, ignoré par `collect`) |

### 4.2 Définition d'un combat retenu

| ID | Règle | Pilier(s) | Jalon | Définition précise | Valeurs de départ (clé) |
|----|-------|-----------|-------|--------------------|-------------------------|
| M7 | Combat retenu | P1, P3 | J0, MVP | Une entrée de battlelog est **retenue** si toutes les conditions suivantes sont vraies : (a) `type` ∈ `RETAINED_BATTLE_TYPES` ; (b) exactement 1 joueur dans `team` et 1 dans `opponent` ; (c) chaque joueur a un tag et exactement 8 cartes, chacune avec un `id` entier ; (d) `battleTime` est lisible. Les autres entrées sont **ignorées mais comptées** dans `collection_runs` : `rejected_other_mode` (échec de (a), avec répartition par `type` dans `notes`), `rejected_not_1v1` (échec de (b)), `rejected_malformed` (échec de (c) ou (d)). | `RETAINED_BATTLE_TYPES = ["pathOfLegend"]` [J0] ; `DECK_SIZE = 8` |
| M8 | Normalisation | P1, P2 | J0, MVP | **Tag** : en majuscules, sans espaces, préfixé par `#`. **Temps** : `battleTime` converti en `timestamptz` UTC, tronqué à la seconde. **Orientation canonique** : le joueur `a` est celui dont le tag est le plus petit (ordre lexicographique), `b` l'autre. Toutes les colonnes `_a` / `_b` suivent cette orientation, quel que soit le log d'origine. **Vainqueur** : `1` si `crowns_a > crowns_b`, `2` si `crowns_b > crowns_a`, `0` en cas d'égalité. **Deck** : les 8 `id` de cartes triés par ordre croissant. Niveaux et variantes sont alignés sur cet ordre trié. | `TAG_PREFIX = "#"` |

### 4.3 Identifiant et déduplication

| ID | Règle | Pilier(s) | Jalon | Définition précise | Valeurs de départ (clé) |
|----|-------|-----------|-------|--------------------|-------------------------|
| M9 | Identifiant de combat | P1 | J0, MVP | `battle_id` = les 8 premiers octets, lus en entier signé big-endian (`bigint`), de `SHA-256("v{BATTLE_ID_VERSION}\|{battle_time ISO-8601 UTC à la seconde}\|{type}\|{tag_a}\|{tag_b}")`, avec `tag_a < tag_b` (M8). L'identifiant est **symétrique** : le même combat vu dans le log de A ou dans celui de B donne le même `battle_id`. Risque de collision sur 10 millions de combats ≈ n²/2⁶⁵ ≈ 3·10⁻⁶ : acceptable. | `BATTLE_ID_VERSION = 1` ; `BATTLE_ID_BYTES = 8` |
| M10 | Upsert, fusion et idempotence | P1, P2 | MVP | Insertion `ON CONFLICT (battle_id)` : on n'écrase **jamais** les données du combat. On ne fait que : passer `seen_by_a` / `seen_by_b` à vrai selon le log d'origine, et remplir `rank_a` / `rank_b` s'ils étaient vides. Chaque joueur reçoit le rang qu'il a dans le classement du passage où il est observé pour la première fois (vide s'il est hors classement). Rejouer un passage sur les mêmes réponses produit **0 nouvelle ligne**. Si les deux côtés diffèrent sur les couronnes ou les decks, on garde la première version et on incrémente `merge_conflicts` (attendu : 0). | — |
| M11 | Cas limites de la déduplication | P1 | J0 (mesure), MVP | **Décalage d'horodatage entre les deux logs** : on suppose que `battleTime` est identique des deux côtés [J0]. J0 mesure la distribution de Δt sur les combats vus des deux côtés. Si Δt = 0 dans au moins 99,9 % des cas, M9 reste tel quel (`DEDUP_TIME_TOLERANCE_S = 0`). Sinon, on règle `DEDUP_TIME_TOLERANCE_S` au p99,9 de Δt, et un combat entrant est fusionné avec un combat existant qui a la même paire, le même `type`, les mêmes deux decks triés et un écart \|Δt\| inférieur ou égal à la tolérance. L'id du premier vu est conservé. On évite volontairement l'arrondi par tranches de temps, qui casse aux bornes. **Adversaire hors du Top 1000** : le combat n'est vu que d'un côté (`seen_by_b = false`, `rank_b` vide). Ce n'est ni une erreur ni un doublon. S'il entre plus tard dans le Top 1000, son log redonne le même `battle_id` et la fusion se fait par M10. **Même joueur sur deux passages** : la partie commune des logs redonne les mêmes ids, comptés en `battles_dup_prev_runs`. **Revanche immédiate de la même paire** : `battleTime` diffère d'au moins la durée d'un combat, donc les ids sont distincts. **Changement de saison** : aucun effet sur l'id. | `DEDUP_TIME_TOLERANCE_S = 0` [J0] |
| M12 | Contrôle des quasi-doublons | P1 | MVP | À chaque passage et dans l'agrégat quotidien, on compte les paires de lignes ayant des `battle_id` différents mais la même paire de tags, le même `type`, les mêmes deux decks et un écart \|Δt\| ≤ `QUASI_DUP_WINDOW_S`. Ce compteur `quasi_duplicates` doit valoir **0**. Toute valeur supérieure à 0 rend le passage `degraded` et déclenche un écart pour le director. | `QUASI_DUP_WINDOW_S = 120` |

### 4.4 Deck canonique, rang, archive

| ID | Règle | Pilier(s) | Jalon | Définition précise | Valeurs de départ (clé) |
|----|-------|-----------|-------|--------------------|-------------------------|
| M13 | Hash de deck canonique | P2, P3 | MVP (stocké), exploité en v0.3 | `deck_hash` = 8 premiers octets, en `bigint` signé, de `SHA-256("{id1}-{id2}-…-{id8}")`, avec les ids triés par ordre croissant et écrits en décimal. Par défaut, les variantes (évolution, héros) **n'entrent pas** dans le hash : elles caractérisent une variante d'un même deck. | `DECK_HASH_INCLUDES_VARIANTS = false` |
| M14 | Niveaux et variantes | P2 | MVP | **Niveaux** : un niveau normalisé sur l'échelle maximale [J0 : `level` brut ou `level + (MAX_CARD_LEVEL − maxLevel)`], codé sur 5 bits par carte dans l'ordre trié, et donc stocké dans un `bigint` de 40 bits utiles. **Variantes** : 2 bits par carte dans l'ordre trié (0 = normale, 1 = évolution, 2 = héros, 3 = réservé), stockés dans un `int4`. Si l'API ne fournit pas l'information, la colonne est vide (pas de 0 inventé). | `MAX_CARD_LEVEL = 16` [J0] ; `LEVEL_BITS = 5` ; `VARIANT_BITS = 2` |
| M15 | Rang au moment de la collecte | P3 | MVP | Le rang de chaque passage est historisé dans `player_rankings` (une ligne par passage et par rang). Dans `battles`, `rank_a` / `rank_b` reprennent le rang du joueur dans le classement du passage où il est observé pour la première fois (M10). Le rang **au moment du combat** est inconnu. On utilise le rang du passage, qui a au plus `COLLECT_INTERVAL_H` heures d'écart. Ce choix est documenté dans le snapshot. | — |
| M16 | Archive brute hors base (D6) | P1, P2, P4 | J0 (mesure), MVP | Par passage, un fichier compressé contient : les pages brutes du classement ; le JSON brut **de chaque combat retenu nouveau** (première observation) ; un manifeste par joueur (statut de l'appel, nombre d'entrées, `battle_id` vus, `type` des entrées ignorées). Ce contenu suffit à reconstruire `battles`, `player_rankings` et les compteurs de `collection_runs` sans rappeler l'API. Les logs complets ne sont pas archivés, à cause du volume (§5.3). La destination (branche `data`, Supabase Storage ou autre) est tranchée par l'architecte. | `ARCHIVE_FORMAT = "jsonl.gz"` ; `ARCHIVE_DAILY_WARN_MB = 10` |

### 4.5 Métriques de qualité (calculées à chaque passage, stockées dans `collection_runs`)

| ID | Métrique | Pilier(s) | Jalon | Formule | Seuils (clé) |
|----|----------|-----------|-------|---------|--------------|
| M17 | Couverture des joueurs | P1 | J0, MVP | `coverage = players_ok / players_targeted`, où `players_targeted` = taille du classement lu (≤ 1 000) et `players_ok` = battlelogs reçus en 2xx. Les 404 restent au dénominateur et sont listés à part (`players_404`). | `COVERAGE_MIN = 0.90` (sinon `degraded`) ; `COVERAGE_TARGET = 0.98` |
| M18 | Taux d'erreurs API | P1 | J0, MVP | `api_error_rate = requêtes logiques en échec après retries / requêtes logiques`. On mesure aussi le taux brut par catégorie : `http_429_rate = réponses 429 / tentatives HTTP`, de même pour 5xx et timeouts, ainsi que `retries_total`. | `API_ERROR_RATE_WARN = 0.02` ; `API_ERROR_RATE_MAX = 0.10` (sinon `degraded`) ; `HTTP_429_RATE_WARN = 0.01` |
| M19 | Nouveaux combats et doublons | P1 | J0, MVP | Sur les entrées retenues vues dans le passage : `battles_new` (insérées), `battles_dup_intra_run` (vues dans deux logs du même passage), `battles_dup_prev_runs` (déjà en base). `dup_rate = (intra + prev) / entrées retenues vues`. `cross_seen_rate = combats du passage vus des deux côtés / battles_new` : c'est le recouvrement entre joueurs. Un `dup_rate` élevé est **normal** et ne signale pas d'erreur. La seule cible stricte est M12. | Pas de seuil bloquant ; suivi de la tendance |
| M20 | Trous probables et combats manqués estimés | P1 | J0, MVP | Pour chaque joueur lu avec succès, soit `L` = `last_battle_time_seen` (dernier combat de tout mode vu lors d'une lecture précédente réussie), `n` = nombre d'entrées du log, `t_old` / `t_new` = entrées la plus ancienne et la plus récente. **Log plein** : `n ≥ BATTLELOG_CAPACITY`. **Recouvrement** : au moins une entrée a `battle_time ≤ L`. **Trou probable** : log plein, sans recouvrement, et `L` connu. Combats manqués estimés pour ce joueur : `max(0, (t_old − L) × (n − 1) / (t_new − t_old)) × part_pol`, où `part_pol` = part d'entrées retenues dans son log. `missed_battles_est` = somme sur les joueurs. Un joueur non lu à un passage (erreur) est rattrapé au passage suivant par la même règle. Les joueurs nouveaux dans le classement (`L` inconnu) sont comptés en `players_new` et non en trou. | `BATTLELOG_CAPACITY = 25` [J0] ; `GAP_PLAYER_RATE_MAX = 0.05` (joueurs en trou / joueurs lus) ; `MISSED_BATTLE_RATE_MAX = 0.03` (`missed_est / (battles_new + missed_est)`) |
| M21 | Statut du passage et signalement | P1, P4 | MVP | `running` à l'ouverture (la ligne est écrite **avant** les appels). En fin de passage : `failed` si le classement est illisible, en cas de 403, de coupe-circuit, ou si le passage n'est pas terminé après `RUN_TIMEOUT_MIN`. Sinon `degraded` si au moins un seuil de M1, M12, M17, M18, M20 ou M25 est franchi. Sinon `ok`. Une ligne restée `running` au passage suivant devient `abandoned`. **Signalement** : `failed` → code de sortie non nul, donc workflow en échec et notification GitHub. `degraded` → annotation `::warning::` dans le workflow et ligne dans l'agrégat quotidien. Aucun trou n'est silencieux. | `RUN_TIMEOUT_MIN = 30` |
| M22 | Retard du cron et passages manqués | P1, P4 | J0, MVP | `cron_delay_s = started_at − scheduled_at`, où `scheduled_at` est le dernier créneau de `COLLECT_CRON` antérieur ou égal à `started_at`. Un **créneau manqué** est un créneau sans passage démarré dans les `COLLECT_SLOT_TOLERANCE_MIN` qui suivent. Il est détecté par le passage suivant et par l'agrégat quotidien. Un **trou de calendrier** est un écart de plus de `COLLECT_MAX_GAP_H` entre deux passages `ok` ou `degraded` consécutifs. | `CRON_DELAY_WARN_MIN = 60` ; `COLLECT_SLOT_TOLERANCE_MIN = 120` ; `COLLECT_MAX_GAP_H = 8` |
| M23 | Durée, minutes Actions, distribution par joueur | P4, P1 | J0, MVP | `duration_s = finished_at − started_at` (temps du script), plus la durée du job si elle est disponible. Minutes facturables projetées sur un mois = Σ des durées de job arrondies à la minute supérieure sur 7 jours glissants × 30/7. On mesure aussi la distribution des combats retenus par joueur et par jour UTC (p50, p90, p99, max), en entrée de M6. | `RUN_DURATION_WARN_MIN = 15` ; `ACTIONS_MINUTES_MONTHLY_BUDGET = 2000` ; `ACTIONS_MINUTES_WARN_RATIO = 0.75` |
| M24 | Rotation du classement | P1, P3 | J0, MVP | `players_entered` / `players_left` = tags présents dans le classement de ce passage et absents du précédent, ou l'inverse. Les combats joués par un sortant depuis sa dernière lecture sont perdus : on les compte comme limite d'échantillonnage, pas comme trou. | Pas de seuil ; mesuré en J0 |
| M25 | Taille de la base et quota | P4 | J0, MVP | Après l'upsert : `db_size_bytes = pg_database_size(current_database())`, `db_size_pct = db_size_bytes / DB_QUOTA_BYTES`. Croissance moyenne sur 7 jours glissants. `days_to_warn = (DB_SIZE_WARN_RATIO × quota − taille) / croissance quotidienne`. Au-dessus de `DB_SIZE_WARN_RATIO`, chaque passage est `degraded` jusqu'à décision de l'humain (Q6). Au-dessus de `DB_SIZE_FAIL_RATIO`, le passage est `failed` **avant** l'écriture. | `DB_QUOTA_BYTES = 500 000 000` ; `DB_SIZE_WARN_RATIO = 0.70` ; `DB_SIZE_FAIL_RATIO = 0.90` ; `DB_DAYS_TO_WARN_MIN = 30` (sinon avertissement) |
| M26 | Agrégat de qualité quotidien | P1 | MVP | Par jour UTC : passages attendus (`24 / COLLECT_INTERVAL_H`), puis passages `ok`, `degraded`, `failed`, `abandoned` et créneaux manqués ; couverture min et moyenne ; taux de joueurs en trou ; `missed_battles_est` et taux de combats manqués ; combats nouveaux par **jour de combat** et par **jour de collecte** ; `quasi_duplicates` ; `merge_conflicts` ; taille de la base et `days_to_warn` ; minutes Actions projetées. Le jour est **valide** si : au moins `COLLECT_RUNS_PER_DAY_MIN` passages `ok`, aucun trou de calendrier, couverture ≥ `COVERAGE_MIN` à chaque passage, taux de trous ≤ `GAP_PLAYER_RATE_MAX`, taux de manqués ≤ `MISSED_BATTLE_RATE_MAX`, `quasi_duplicates = 0`. | Clés ci-dessus ; produit par `python -m tracker.quality` |

---

## 5. Modèle de données logique (D6)

Le schéma physique (types exacts, index, RLS) revient au game-architect. Ce modèle fixe le **contenu**.

### 5.1 Tables

**`battles`**, une ligne par combat retenu et dédupliqué :

| Colonne | Type logique | Règle |
|---|---|---|
| `battle_id` | `bigint`, clé primaire | M9 |
| `battle_time` | `timestamptz` | M8 |
| `battle_type` | `smallint` (code) ou `text` court | M7 |
| `tag_a`, `tag_b` | `text` (≈ 9–10 caractères) | M8, `tag_a < tag_b` |
| `crowns_a`, `crowns_b` | `smallint` | |
| `winner` | `smallint` : 0 = égalité, 1 = a, 2 = b | M8 |
| `deck_a`, `deck_b` | `int4[8]`, triés par ordre croissant | M8 |
| `deck_hash_a`, `deck_hash_b` | `bigint` | M13 |
| `levels_a`, `levels_b` | `bigint` (5 bits × 8), vide si inconnu | M14 |
| `variants_a`, `variants_b` | `int4` (2 bits × 8), vide si inconnu | M14 |
| `tower_a`, `tower_b` | `int4`, vide si absent [J0] | |
| `rank_a`, `rank_b` | `smallint`, vide si hors classement | M10, M15 |
| `seen_by_a`, `seen_by_b` | `boolean` | M10 |
| `first_run_id` | `int4` → `collection_runs` | |

**`players`** (table technique, aucune donnée de profil, cf. anti-objectif « pas de suivi de joueurs pour eux-mêmes ») : `tag` (clé primaire), `last_battle_time_seen` (M20), `last_fetch_run_id`, `first_seen_run_id`. **Pas de nom**, ni de clan, ni de trophées.

**`player_rankings`** : `run_id`, `rank`, `tag`, `rating` (score Path of Legends [J0]) ; clé primaire `(run_id, rank)`.

**`collection_runs`**, une ligne par passage : `run_id`, `trigger` (schedule/manual), `scheduled_at`, `started_at`, `finished_at`, `status` (M21), `git_sha`, `config_hash` (hash des valeurs de config, pour P2), `season_id` [J0], `ranking_size`, `players_targeted`, `players_ok`, `players_404`, `players_error`, `players_new`, `players_entered`, `players_left`, `players_log_full`, `players_gap_probable`, `requests_total`, `http_attempts`, `http_429`, `http_5xx`, `http_timeout`, `retries_total`, `entries_seen` (tous modes), `rejected_other_mode`, `rejected_not_1v1`, `rejected_malformed`, `retained_seen`, `battles_new`, `battles_dup_intra_run`, `battles_dup_prev_runs`, `cross_seen`, `merge_conflicts`, `quasi_duplicates`, `missed_battles_est`, `cron_delay_s`, `duration_s`, `db_size_bytes`, `db_size_pct`, `archive_ref`, `archive_bytes`, `notes` (`jsonb` : répartition des `type` ignorés, distribution M23, messages d'erreur résumés).

**Agrégat de qualité quotidien (M26)** : vue ou table, au choix de l'architecte.

### 5.2 Estimation de taille (à remesurer en J0, puis au premier jour du MVP)

Par combat, dans `battles` :

| Élément | Octets |
|---|---|
| En-tête de tuple et pointeur | ≈ 28 |
| `battle_id`, `battle_time` | 16 |
| `battle_type`, couronnes, `winner`, rangs | ≈ 12 |
| Tags (2 × ≈ 11) | ≈ 22 |
| Decks `int4[8]` (2 × ≈ 56, en-tête de tableau compris) | ≈ 112 |
| Hashes, niveaux (bigint) | 32 |
| Variantes, tours, `first_run_id` | 20 |
| Booléens et alignement | ≈ 10 |
| **Ligne** | **≈ 250** |
| Index : clé primaire et `battle_time` (≈ 2 × 20–25) | ≈ 50 |
| **Total par combat** | **≈ 300** |

Volume journalier. Hypothèse : 1 000 joueurs × *b* combats Path of Legends par jour, dont une part *f* avec les deux joueurs dans le Top 1000. Combats uniques ≈ 1 000 × *b* × (1 − *f*/2).

| Scénario | *b* | *f* | Combats uniques/jour | `battles`/jour | + `player_rankings` (4 000 lignes × ≈ 80 o) | Total/jour | Jours avant 70 % (350 Mo) |
|---|---|---|---|---|---|---|---|
| Bas | 6 | 0,3 | ≈ 5 100 | ≈ 1,5 Mo | ≈ 0,3 Mo | ≈ 1,8 Mo | ≈ 190 |
| Central | 12 | 0,4 | ≈ 9 600 | ≈ 2,9 Mo | ≈ 0,3 Mo | ≈ 3,2 Mo | ≈ 110 |
| Haut | 25 | 0,4 | ≈ 20 000 | ≈ 6,0 Mo | ≈ 0,3 Mo | ≈ 6,3 Mo | ≈ 55 |

`collection_runs` et `players` sont négligeables (< 0,05 Mo/jour). La part du quota déjà occupée par les schémas système de Supabase est [J0].

### 5.3 Archive brute (M16)
Un combat brut fait environ 3 à 5 Ko de JSON (les URL d'icônes, répétitives, se compressent bien). Après gzip, on compte environ 0,3 à 0,5 Ko par combat. Pour le scénario central, cela donne **≈ 3 à 5 Mo/jour**, soit ≈ 100 à 150 Mo/mois [J0]. Archiver les logs complets de 1 000 joueurs coûterait environ 8 Mo compressés par passage (≈ 1 Go/mois) : c'est écarté.

---

## 6. Critères de réussite d'un passage et d'un jour (remplace « victoire / défaite / score »)
- **Passage :** statut `ok`, `degraded` ou `failed` selon M21.
- **Jour :** valide ou invalide selon M26.
- **Jalon MVP :** 7 jours valides consécutifs (§9.2).

## 7. Progression (remplace « progression et difficulté »)
J0 tranche les points [J0] et fixe `COLLECT_INTERVAL_H`, `BATTLELOG_CAPACITY`, `RETAINED_BATTLE_TYPES`, `MAX_REQUESTS_PER_SECOND` et `DEDUP_TIME_TOLERANCE_S`. La spec passe ensuite en version 2 avec les valeurs mesurées. Le MVP fait tourner la collecte réelle sur Supabase jusqu'à 7 jours valides consécutifs.

---

## 8. J0 — Mesures exigées (rapport `docs/qa/FAISABILITE.md`)

**Protocole.** Workflow de sonde (`workflow_dispatch`, puis cron temporaire) sur le Top 1000 complet, **toutes les heures pendant 48 h**, soit 48 passages et ≈ 48 000 appels. Les résultats sont stockés en artefacts ou en fichiers, car Supabase n'est pas requis en J0. Les cadences de 2, 3, 4 et 6 h sont **simulées** en ne gardant qu'un sous-ensemble des passages horaires (par exemple 0 h, 6 h, 12 h, 18 h). On mesure ainsi ce qu'une cadence donnée aurait manqué. Coût estimé : 48 × ≈ 3 min ≈ 150 min Actions.

| # | Question à trancher | Mesure | Go | Go sous condition | No-go |
|---|---|---|---|---|---|
| J0-1 | Accès API depuis un runner GitHub via le proxy | Taux de réponses 2xx sur toutes les tentatives | ≥ 99 % et 0 réponse 403 | 95–99 % (ajuster M4/M5) | < 95 % ou 403 persistant → escalade au director (P4 en jeu) |
| J0-2 | Classement Path of Legends lisible jusqu'à 1 000 | Taille obtenue, nombre de pages, champs, durée | 1 000 joueurs en ≤ 10 appels | 900–999 joueurs (`RANKING_MIN_SIZE`) | Endpoint indisponible |
| J0-3 | Contenu du battlelog | `BATTLELOG_CAPACITY` observée, valeur de `type` Path of Legends, part des combats retenus, champs des cartes (niveau, évolution, héros, tour) | Tous les champs de M7, M8, M14 identifiés | Niveaux ou variantes absents (colonnes laissées vides) | Pas de cartes ou pas de tags |
| J0-4 | **Fréquence suffisante ?** | Taux de joueurs en trou et taux de combats manqués (M20) par cadence simulée | À 6 h : taux de trous ≤ 5 % **et** taux de manqués ≤ 3 % | Seuils atteints seulement à 3 ou 4 h, avec des minutes Actions dans le budget (J0-8) → `COLLECT_INTERVAL_H` réduit | Seuils non atteints même à 2 h → décision du director (perte documentée ou autre source) |
| J0-5 | **Volume réel** | Combats Path of Legends uniques par jour ; distribution par joueur et par jour (p50/p90/p99/max) | Mesuré sur 2 jours complets | — | — |
| J0-6 | **Recouvrement entre joueurs et déduplication** | `cross_seen_rate` ; distribution de Δt de `battleTime` entre les deux côtés ; couronnes en miroir ; `merge_conflicts` | Δt = 0 dans ≥ 99,9 % des cas et 0 conflit → M9 tel quel | Δt non nul mais borné (p99,9 ≤ 60 s) → `DEDUP_TIME_TOLERANCE_S` | Δt non borné ou decks incohérents → refonte de M9 |
| J0-7 | **Durée d'une collecte** | p50 et p95 de `duration_s` et de la durée du job ; taux de 429 au débit configuré | p95 du job ≤ 10 min, 429 ≤ 1 % | p95 ≤ 15 min | > 30 min |
| J0-8 | **Minutes Actions** (repo privé, Q7) | Projection mensuelle à la cadence retenue | ≤ 1 500 min/mois (75 % de 2 000) | 1 500–2 000 → repo public ou cadence revue (décision de l'humain) | > 2 000 sans alternative |
| J0-9 | **Retard réel du cron** | p50, p95 et max de `cron_delay_s` ; créneaux manqués sur 48 h | p95 ≤ 30 min, 0 créneau manqué | p95 ≤ 60 min ou 1 créneau manqué | Créneaux manqués > 5 % |
| J0-10 | **Taille de la base** | Octets par combat mesurés (`pg_column_size` et taille des index sur un Postgres de test, ou sur Supabase si le projet existe ; sinon calcul §5.2 sur le volume J0-5) ; jours avant 70 % | ≥ 90 jours avant 70 % | 30–90 jours → la question Q6 (rétention ou Pro) devient bloquante avant le MVP | < 30 jours |
| J0-11 | Archive brute | Mo compressés par jour (M16) | ≤ 5 Mo/jour | 5–10 Mo/jour | > 10 Mo/jour → revoir le contenu de l'archive |
| J0-12 | Rotation du classement | `players_entered` et `players_left` par tranche de 6 h (M24) | Mesuré | — | — |

Le rapport donne pour chaque question le chiffre, la taille d'échantillon, la période mesurée et la conclusion go / go sous condition / no-go. Il propose les valeurs de config à reprendre en version 2 de la spec.

---

## 9. Périmètre et critères d'acceptation

### 9.1 J0 — Faisabilité
Périmètre : M1, M4, M5, M7, M8, M9, M11 (mesure), M16 (mesure), M17–M20, M22–M25 (mesure), sans Supabase obligatoire.

- [ ] Un passage complet (classement + 1 000 battlelogs) s'exécute depuis un runner GitHub Actions via le proxy, sans secret dans le code ni dans les logs (`CR_API_TOKEN` masqué).
- [ ] Les 48 passages horaires sont exécutés, ou l'écart est documenté avec sa cause.
- [ ] `docs/qa/FAISABILITE.md` répond aux questions J0-1 à J0-12 avec des chiffres **mesurés**, la taille d'échantillon et une conclusion go / go sous condition / no-go pour chacune.
- [ ] Tous les points marqués [J0] dans cette spec sont tranchés ou explicitement reportés.
- [ ] Les valeurs proposées pour `COLLECT_INTERVAL_H`, `BATTLELOG_CAPACITY`, `RETAINED_BATTLE_TYPES`, `MAX_REQUESTS_PER_SECOND`, `DEDUP_TIME_TOLERANCE_S` et `MAX_CARD_LEVEL` figurent dans le rapport.
- [ ] Sur les données J0, recalculer `battle_id` deux fois à partir des réponses archivées donne exactement les mêmes ids (déterminisme, P2).

### 9.2 MVP — Collecte fiable
Périmètre : toutes les règles M1–M26 (M6 en clé seulement), tables `battles`, `players`, `player_rankings`, `collection_runs`, agrégat quotidien, archive brute.

- [ ] **7 jours UTC consécutifs valides** au sens de M26 : chacun compte ≥ 4 passages `ok` et aucun écart de plus de 8 h entre deux passages réussis.
- [ ] **0 doublon** : `quasi_duplicates = 0` et `merge_conflicts = 0` sur l'ensemble des 7 jours. Une requête du QA indépendante du code (même paire, même type, mêmes decks, \|Δt\| ≤ 120 s) renvoie 0 ligne.
- [ ] **Couverture ≥ 90 %** à chaque passage des 7 jours. La couverture moyenne et la couverture minimale sont reportées.
- [ ] **Aucun trou non signalé** : chaque créneau manqué, chaque passage `degraded`, `failed` ou `abandoned` et chaque joueur en trou probable apparaît dans `collection_runs` ou dans l'agrégat quotidien. Le QA confronte la liste des exécutions du workflow GitHub aux lignes de `collection_runs` : aucune exécution sans ligne, aucune ligne sans exécution.
- [ ] Taux de joueurs en trou ≤ 5 % et taux de combats manqués estimé ≤ 3 % chaque jour.
- [ ] **Idempotence** : relancer manuellement un passage juste après un autre insère seulement les combats réellement nouveaux, et une réinjection des mêmes réponses archivées insère 0 ligne.
- [ ] **Reproductibilité (P1, P2)** : la reconstruction de `battles` depuis l'archive brute d'au moins un jour donne exactement le même ensemble de `battle_id` et les mêmes valeurs de colonnes.
- [ ] Orientation canonique vérifiée sur un échantillon de 50 combats : `tag_a < tag_b`, `winner` cohérent avec les couronnes, decks de 8 ids triés.
- [ ] Seuls les combats de `RETAINED_BATTLE_TYPES` en 1v1 sont en base. Les entrées ignorées sont comptées, avec la répartition par type.
- [ ] `db_size_bytes` est renseigné à chaque passage. La projection `days_to_warn` est publiée chaque jour. Un test montre qu'au-dessus de 70 % le passage passe en `degraded`.
- [ ] Les minutes Actions consommées sur les 7 jours sont reportées, avec leur projection mensuelle.
- [ ] La table `players` ne contient ni nom ni autre donnée de profil.

### Plus tard
- **v0.2 :** usage et winrate par carte et par segment, plafond M6 appliqué, moyennes 3/7/14 j, signaux RISING/FALLING/ANOMALY avec échantillon minimal, snapshot JSON, rapport Claude.
- **v0.3 :** archétypes et variantes de deck à partir de `deck_hash` et des variantes, co-occurrence P(B|A), NEW_DECK_EMERGING, alertes Discord.
- **v0.4 :** site Next.js sur Vercel, en lecture seule sur Supabase (RLS).
- **v1 :** prédiction J+7 et backtest sur ≥ 4 semaines.

---

## 10. Questions ouvertes
1. **Destination de l'archive brute** (M16, D6) : branche `data` du repo (≈ 100–150 Mo/mois, lourd pour git sur un an), Supabase Storage (1 Go gratuit, plein en ≈ 7–10 mois) ou autre. À trancher par l'architecte et le director après J0-11.
2. **Joueurs sortants** (M24) : faut-il relire une dernière fois les joueurs sortis du Top 1000 depuis le passage précédent, pour récupérer leurs derniers combats ? C'est un coût de quelques dizaines d'appels. Par défaut : non, on mesure seulement en J0.
3. **Début de saison** : si le classement compte moins de 900 joueurs pendant plusieurs jours, ces jours comptent-ils pour les 7 jours du MVP ? Par défaut : non (passages `degraded`).
4. **Niveaux en Path of Legends** : les niveaux sont-ils plafonnés ou normalisés dans ce mode ? S'ils le sont, M14 n'apporte rien et peut être retiré. [J0]
5. **Rang au moment du combat** (M15) : l'approximation par le rang du passage (au plus 6 h d'écart) est-elle acceptable pour la segmentation en v0.2 ? Par défaut : oui, documentée dans le snapshot.

## 11. Journal des modifications
| Version | Date | Changement | Raison | Décision liée |
|---------|------|------------|--------|---------------|
| 1 | 2026-11-12 | Création : sources, combat retenu, identifiant et déduplication, modèle compact, règles de collecte, métriques de qualité M1–M26, mesures J0 avec seuils go/no-go, critères d'acceptation J0 et MVP | Lot L2, cadrage J0 et MVP | D1, D3, D4, D5, D6, Q3, Q4, Q6 |
