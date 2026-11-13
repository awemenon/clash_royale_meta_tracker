# Clash Royale Meta Tracker — Spécification fonctionnelle (ex-GDD)

> Propriétaire unique : **game-designer** (seul à modifier ce fichier).
> Garant de son application : **director**.
> Découle de `docs/studio/VISION.md` (piliers P1–P4, anti-objectifs) et couvre en détail les jalons **J0 — Faisabilité** et **MVP — Collecte fiable** de `docs/studio/ROADMAP.md`.
> Adaptation D1 : ce fichier tient lieu de GDD. Les « mécaniques » `M…` sont des **règles et métriques chiffrées**.
> Version : **1.2** — 2026-11-13

**Conventions**
- Les clés de configuration sont en `SCREAMING_SNAKE_CASE` et vivent dans `tracker/config.py` (D12). Toutes les valeurs ci-dessous sont des **valeurs de départ**.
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
- **Chaque jour :** agrégat de qualité quotidien dans la table `quality_daily` (passages attendus et réalisés, couverture, trous probables, taille de la base, projection du quota).
- **Sur le jalon :** J0 mesure et tranche les points [J0]. Le MVP accumule 7 jours consécutifs vérifiés par le QA.

---

## 3. Sources de données

| Source | Usage | Détails connus | À confirmer en J0 |
|---|---|---|---|
| API officielle Clash Royale, via le proxy RoyaleAPI | Toutes les lectures | Base `https://proxy.royaleapi.dev/v1`, équivalente à `https://api.clashroyale.com/v1`. Jeton Bearer `CR_API_TOKEN` créé pour l'IP du proxy (Q5). | [J0] IP à autoriser sur developer.clashroyale.com. Le proxy accepte-t-il les appels depuis les runners GitHub ? Limites de débit du proxy et de la clé. |
| Classement Path of Legends global, saison courante | Population suivie (M1) | Pagination par curseur (`limit`, `after`) jusqu'au rang 1 000. | [J0] Chemin exact de l'endpoint (saison courante ou `{seasonId}`), identifiant `global` ou numérique de la location, `limit` maximal par page, champs renvoyés (`rank`, `tag`, `eloRating` ou équivalent). Comportement en début de saison (classement vide ou partiel). |
| `GET /players/{tag}/battlelog` (tag encodé `%23…`) | Combats | Renvoie les derniers combats du joueur, **tous modes confondus**, environ 25 à 30. | [J0] Nombre maximal d'entrées (`BATTLELOG_CAPACITY`). Valeur exacte de `type` pour Path of Legends. Format de `battleTime`. Champs des cartes : `id`, `level`, `maxLevel`, `evolutionLevel`, éventuel marqueur de héros. Présence et nom du champ de la tour (`supportCards`). Le champ `crowns` est-il omis quand il vaut 0 (D21) ? Symétrie du combat entre les deux logs (même `battleTime`, couronnes inversées). |

Aucun autre endpoint n'est utilisé en J0 ni dans le MVP. L'API n'est jamais appelée par des outils de Claude (D4).

---

## 4. Règles (mécaniques M…)

### 4.1 Population et collecte

| ID | Règle | Pilier(s) | Jalon | Définition précise | Valeurs de départ (clé) |
|----|-------|-----------|-------|--------------------|-------------------------|
| M1 | Population suivie | P1, P3 | J0, MVP | À chaque passage, on lit le classement Path of Legends global de la saison courante, page par page, jusqu'au rang `RANKING_TARGET_SIZE`. Les joueurs visés sont **les joueurs de ce classement, à ce passage**. Si le classement n'a pas pu être lu après retries, le passage est `failed` (M21). S'il compte moins de `RANKING_MIN_SIZE` joueurs (début de saison), le passage est `degraded` et la couverture se calcule sur la taille réelle. | `RANKING_TARGET_SIZE = 1000` ; `RANKING_PAGE_SIZE = 1000` [J0] ; `RANKING_MIN_SIZE = 900` |
| M2 | Segments | P3 | MVP | Segments **emboîtés**, définis par le rang au passage : Top 100 = rangs 1–100, Top 500 = 1–500, Top 1000 = 1–1000. Le segment n'est pas stocké : il se déduit du rang (M10). | `SEGMENT_BOUNDS = [100, 500, 1000]` |
| M3 | Calendrier | P1, P4 | MVP | Cron GitHub Actions toutes les 6 h, à une minute décalée pour éviter la congestion des heures pleines. Un seul passage à la fois (groupe de concurrence du workflow). Lancement manuel possible (`workflow_dispatch`), marqué `trigger = manual`. La fréquence finale est fixée par J0 (§8). | `COLLECT_CRON = "17 */6 * * *"` ; `COLLECT_INTERVAL_H = 6` ; `COLLECT_RUNS_PER_DAY_MIN = 4` |
| M4 | Débit et concurrence | P1, P4 | J0, MVP | Les battlelogs sont lus en parallèle, avec un plafond global de requêtes par seconde (seau à jetons) partagé par toutes les tâches. **Pas de rafale (D22)** : le seau a une capacité d'**un seul jeton**, rechargé toutes les `1 / MAX_REQUESTS_PER_SECOND` s (100 ms au départ). Deux départs de requêtes consécutifs sont donc toujours séparés d'au moins cet intervalle, y compris au démarrage et après une pause. La capacité n'est pas une clé de config : elle vaut 1 par définition. Un passage fait environ 1 000 appels de battlelog et 1 à 10 appels de classement. Durée réseau attendue : 1 000 / 10 = 100 s. | `MAX_CONCURRENCY = 8` ; `MAX_REQUESTS_PER_SECOND = 10` [J0] ; `REQUEST_TIMEOUT_S = 10` |
| M5 | Retries et erreurs | P1 | J0, MVP | **429** : on attend `Retry-After` s'il est fourni, sinon backoff ; tout le débit est mis en pause `RATE_LIMIT_COOLDOWN_S`. **5xx, timeout, erreur réseau** : avant le retry n (n = 1, 2, 3), attente `min(RETRY_BACKOFF_BASE_S × 2^(n−1) × (1 + u), RETRY_BACKOFF_MAX_S)`, avec `u` tiré uniformément dans `[−RETRY_JITTER, +RETRY_JITTER]`. **Le plafond est absolu (D22)** : on applique d'abord le jitter, puis on plafonne, si bien qu'aucune attente ne dépasse jamais `RETRY_BACKOFF_MAX_S` (30 s). Aux valeurs de départ, les attentes vont de 1,6–2,4 s à 6,4–9,6 s, et le plafond ne sert que si l'on augmente `RETRY_MAX_ATTEMPTS` ou `RETRY_BACKOFF_BASE_S`. **404** (tag inconnu ou banni) : pas de retry, compté à part. **403** : clé ou IP refusée, le passage s'arrête immédiatement en `failed`. **Coupe-circuit** : il ne juge **que les `ABORT_MIN_CALLS` premières requêtes logiques** du passage (D22). Si au moins `ABORT_ERROR_RATE` d'entre elles (soit ≥ 25 sur 50) échouent après retries, le passage s'arrête en `failed` (API indisponible). Passé ces 50 appels, le coupe-circuit ne se déclenche plus : une dégradation plus tardive est captée par M18 (`degraded`), pas par un arrêt. | `RETRY_MAX_ATTEMPTS = 4` (1 essai + 3 retries) ; `RETRY_BACKOFF_BASE_S = 2` ; `RETRY_BACKOFF_MAX_S = 30` ; `RETRY_JITTER = 0.2` ; `RATE_LIMIT_COOLDOWN_S = 10` ; `ABORT_ERROR_RATE = 0.5` ; `ABORT_MIN_CALLS = 50` |
| M6 | Plafond par joueur au calcul (Q4) | P1, P3 | MVP (clé seulement), appliqué en v0.2 | La collecte garde **tous** les combats retenus (M7). Le plafond « N combats les plus récents par joueur et par jour » ne s'applique **qu'au calcul** des statistiques. Il porte sur le joueur observé, en ordre décroissant de `battle_time`, par jour UTC. Pour le MVP, on mesure seulement la distribution des combats par joueur et par jour (M23), qui servira à fixer N. | `PER_PLAYER_DAILY_CAP = 10` ; `PER_PLAYER_DAILY_CAP_ENABLED = true` (lu par `analyze`, ignoré par `collect`) |

### 4.2 Définition d'un combat retenu

| ID | Règle | Pilier(s) | Jalon | Définition précise | Valeurs de départ (clé) |
|----|-------|-----------|-------|--------------------|-------------------------|
| M7 | Combat retenu | P1, P3 | J0, MVP | Une entrée de battlelog est **retenue** si toutes les conditions suivantes sont vraies : (a) `type` ∈ `RETAINED_BATTLE_TYPES` ; (b) `team` et `opponent` sont des listes, avec exactement 1 joueur dans chacune ; (c) chaque joueur a un tag, un champ `crowns` **entier** et exactement 8 cartes, chacune avec un `id` entier, et les deux tags normalisés (M8) sont **différents** ; (d) `battleTime` est lisible. Les conditions sont testées **dans l'ordre (a) → (b) → (c) → (d)**, et une entrée rejetée n'est comptée qu'une fois, au premier test qui échoue. Les autres entrées sont **ignorées mais comptées** dans `collection_runs` : `rejected_other_mode` (échec de (a), avec répartition par `type` dans `notes`), `rejected_not_1v1` (`team` et `opponent` sont des listes, mais pas d'exactement 1 joueur chacune), `rejected_malformed` (échec de (c) ou (d), **ou** `team` / `opponent` absent ou qui n'est pas une liste, D21). **Précisions D21** : une entrée sans `crowns` entier pour l'un des joueurs (champ absent, nul, non entier) est `rejected_malformed`, on n'invente jamais `crowns = 0`. Un combat contre soi-même (même tag normalisé des deux côtés) est `rejected_malformed`, car l'orientation `tag_a < tag_b` serait impossible. **[J0]** J0-3 doit vérifier si l'API **omet `crowns` quand il vaut 0** : si oui, la règle sur `crowns` est à revoir en v2 de la spec, faute de quoi toutes les défaites 0 couronne seraient rejetées. Comme (a) passe en premier, les **vrais combats 2v2** (leur `type` n'est pas dans `RETAINED_BATTLE_TYPES`) tombent en `rejected_other_mode`. `rejected_not_1v1` est un **garde-fou** : il ne compte qu'une entrée de type retenu sans exactement un joueur de chaque côté, et sa valeur attendue est **≈ 0** (D18, à confirmer en J0-3). Une valeur non nulle signale un changement de format de l'API et doit être remontée dans le rapport J0 ou dans un écart. | `RETAINED_BATTLE_TYPES = ["pathOfLegend"]` [J0] ; `DECK_SIZE = 8` |
| M8 | Normalisation | P1, P2 | J0, MVP | **Tag** : en majuscules, sans espaces, préfixé par `#`. **Temps** : `battleTime` converti en `timestamptz` UTC, tronqué à la seconde. **Orientation canonique** : le joueur `a` est celui dont le tag normalisé est le plus petit (ordre lexicographique des octets ASCII, c'est-à-dire le tri natif des chaînes Python), `b` l'autre. En base, toutes les colonnes de tag joueur (`battles.tag_a`, `battles.tag_b`, `players.tag`, `player_rankings.tag`) sont en `text COLLATE "C"` (D19), pour que la contrainte `tag_a < tag_b` compare les octets ASCII exactement comme M8, quelle que soit la collation par défaut de la base. Toutes les colonnes `_a` / `_b` suivent cette orientation, quel que soit le log d'origine. **Vainqueur** : `1` si `crowns_a > crowns_b`, `2` si `crowns_b > crowns_a`, `0` en cas d'égalité. **Deck** : les 8 `id` de cartes triés par ordre croissant. Niveaux et variantes sont alignés sur cet ordre trié. | `TAG_PREFIX = "#"` |

### 4.3 Identifiant et déduplication

| ID | Règle | Pilier(s) | Jalon | Définition précise | Valeurs de départ (clé) |
|----|-------|-----------|-------|--------------------|-------------------------|
| M9 | Identifiant de combat | P1 | J0, MVP | `battle_id` = les `BATTLE_ID_BYTES` premiers octets, lus en entier signé big-endian (`bigint`), du SHA-256 de la chaîne UTF-8 `v{BATTLE_ID_VERSION}\|{battle_time}\|{type}\|{tag_a}\|{tag_b}`, avec `tag_a < tag_b` (M8). **Format exact des champs** (implémenté par `tracker/ids.py`) : `battle_time` est le temps normalisé M8 écrit `AAAA-MM-JJTHH:MM:SSZ` (UTC, à la seconde, sans fraction, suffixe `Z` ; format `strftime` `%Y-%m-%dT%H:%M:%SZ`), et non la chaîne `battleTime` brute de l'API ; `type` est la valeur **brute** du champ `type` de l'API, sans changement de casse ; `tag_a` et `tag_b` sont les tags **normalisés** M8, avec le préfixe `#` ; séparateur `\|`, aucun espace. **Exemple** : combat du 10/11/2026 à 18:32:45 UTC entre `#9CQ2U8LG` et `#20RJ8YQ` → chaîne hachée `v1\|2026-11-10T18:32:45Z\|pathOfLegend\|#20RJ8YQ\|#9CQ2U8LG`. L'identifiant est **symétrique** : le même combat vu dans le log de A ou dans celui de B donne le même `battle_id`. Risque de collision sur 10 millions de combats ≈ n²/2⁶⁵ ≈ 3·10⁻⁶ : acceptable. | `BATTLE_ID_VERSION = 1` ; `BATTLE_ID_BYTES = 8` |
| M10 | Upsert, fusion et idempotence | P1, P2 | MVP | Insertion `ON CONFLICT (battle_id)` : on n'écrase **jamais** les données du combat. On ne fait que : passer `seen_by_a` / `seen_by_b` à vrai selon le log d'origine, et remplir `rank_a` / `rank_b` s'ils étaient vides. Chaque joueur reçoit le rang qu'il a dans le classement du passage où il est observé pour la première fois (vide s'il est hors classement). Rejouer un passage sur les mêmes réponses produit **0 nouvelle ligne**. Si les deux côtés diffèrent sur les couronnes ou les decks, on garde la première version et on incrémente `merge_conflicts` (attendu : 0). | — |
| M11 | Cas limites de la déduplication | P1 | J0 (mesure), MVP | **Décalage d'horodatage entre les deux logs** : on suppose que `battleTime` est identique des deux côtés [J0]. J0 mesure la distribution de Δt sur les combats vus des deux côtés. Si Δt = 0 dans au moins 99,9 % des cas, M9 reste tel quel (`DEDUP_TIME_TOLERANCE_S = 0`). Sinon, on règle `DEDUP_TIME_TOLERANCE_S` au p99,9 de Δt, et un combat entrant est fusionné avec un combat existant qui a la même paire, le même `type`, les mêmes deux decks triés et un écart \|Δt\| inférieur ou égal à la tolérance. L'id du premier vu est conservé. On évite volontairement l'arrondi par tranches de temps, qui casse aux bornes. **Adversaire hors du Top 1000** : le combat n'est vu que d'un côté (`seen_by_b = false`, `rank_b` vide). Ce n'est ni une erreur ni un doublon. S'il entre plus tard dans le Top 1000, son log redonne le même `battle_id` et la fusion se fait par M10. **Même joueur sur deux passages** : la partie commune des logs redonne les mêmes ids, comptés en `battles_dup_prev_runs`. **Revanche immédiate de la même paire** : `battleTime` diffère d'au moins la durée d'un combat, donc les ids sont distincts. **Changement de saison** : aucun effet sur l'id. | `DEDUP_TIME_TOLERANCE_S = 0` [J0] |
| M12 | Contrôle des quasi-doublons | P1 | MVP | À chaque passage et dans l'agrégat quotidien, on compte les paires de lignes ayant des `battle_id` différents mais la même paire de tags, le même `type`, les mêmes deux decks et un écart \|Δt\| ≤ `QUASI_DUP_WINDOW_S`. Ce compteur `quasi_duplicates` doit valoir **0**. Toute valeur supérieure à 0 rend le passage `degraded` et déclenche un écart pour le director. | `QUASI_DUP_WINDOW_S = 120` |

### 4.4 Deck canonique, rang, archive

| ID | Règle | Pilier(s) | Jalon | Définition précise | Valeurs de départ (clé) |
|----|-------|-----------|-------|--------------------|-------------------------|
| M13 | Hash de deck canonique | P2, P3 | MVP (stocké), exploité en v0.3 | `deck_hash` = les `DECK_HASH_BYTES` premiers octets, lus en entier signé big-endian (`bigint`), du SHA-256 de la chaîne UTF-8 `{id1}-{id2}-…-{id8}`, avec les ids triés par ordre croissant, écrits en décimal sans zéro initial et séparés par `-`. Exemple de chaîne : `26000000-26000001-26000010-26000014-26000021-26000030-28000000-28000008`. Par défaut, les variantes (évolution, héros) **n'entrent pas** dans le hash : elles caractérisent une variante d'un même deck. | `DECK_HASH_BYTES = 8` ; `DECK_HASH_INCLUDES_VARIANTS = false` |
| M14 | Niveaux et variantes | P2 | MVP | **Niveaux** : un niveau normalisé sur l'échelle maximale [J0 : `level` brut ou `level + (MAX_CARD_LEVEL − maxLevel)`], codé sur 5 bits par carte dans l'ordre trié, et donc stocké dans un `bigint` de 40 bits utiles. **Variantes** : 2 bits par carte dans l'ordre trié (0 = normale, 1 = évolution, 2 = héros, 3 = réservé), stockés dans un `int4`. Si l'API ne fournit pas l'information, la colonne est vide (pas de 0 inventé). | `MAX_CARD_LEVEL = 16` [J0] ; `LEVEL_BITS = 5` ; `VARIANT_BITS = 2` |
| M15 | Rang au moment de la collecte | P3 | MVP | Le rang de chaque passage est historisé dans `player_rankings` (une ligne par passage et par rang). Dans `battles`, `rank_a` / `rank_b` reprennent le rang du joueur dans le classement du passage où il est observé pour la première fois (M10). Le rang **au moment du combat** est inconnu. On utilise le rang du passage, qui a au plus `COLLECT_INTERVAL_H` heures d'écart. Ce choix est documenté dans le snapshot. | — |
| M16 | Archive brute hors base (D6) | P1, P2, P4 | J0 (mesure), MVP | Par passage, un fichier compressé contient : les pages brutes du classement ; le JSON brut **de chaque combat retenu nouveau** (première observation) ; un manifeste par joueur (statut de l'appel, nombre d'entrées, `battle_id` vus, `type` des entrées ignorées). Ce contenu suffit à reconstruire `battles`, `player_rankings` et les compteurs de `collection_runs` sans rappeler l'API. **MVP** : les logs complets ne sont pas archivés, à cause du volume (§5.3). L'archive va dans les assets de la release mensuelle `archive-AAAA-MM` (mois UTC de `started_at`), un fichier par passage (D9) ; `archive_ref` et `archive_bytes` la référencent dans `collection_runs`. **Exception J0 (D17)** : la sonde archive les pages de classement et les battlelogs **complets** bruts dans la release `j0-probe`, pour permettre le rejeu et la vérification du déterminisme. J0-11 mesure la taille de l'archive M16 en recompressant les seuls combats nouveaux. | `ARCHIVE_FORMAT = "jsonl.gz"` ; `ARCHIVE_DAILY_WARN_MB = 10` |

### 4.5 Métriques de qualité (calculées à chaque passage, stockées dans `collection_runs`)

| ID | Métrique | Pilier(s) | Jalon | Formule | Seuils (clé) |
|----|----------|-----------|-------|---------|--------------|
| M17 | Couverture des joueurs | P1 | J0, MVP | `coverage = players_ok / players_targeted`, où `players_targeted` = taille du classement lu (≤ 1 000) et `players_ok` = battlelogs reçus en 2xx. Les 404 restent au dénominateur et sont listés à part (`players_404`). `degraded` si `coverage < COVERAGE_MIN` (une couverture égale à 0,90 passe). | `COVERAGE_MIN = 0.90` (sinon `degraded`) ; `COVERAGE_TARGET = 0.98` (avertissement seulement, §4.6) |
| M18 | Taux d'erreurs API | P1 | J0, MVP | `api_error_rate = requêtes logiques en échec après retries / requêtes logiques`. **Les 404 ne sont pas des échecs (D23)** : une requête terminée en 404 compte au dénominateur, pas au numérateur (elle est suivie par `players_404`, M17). Un échec = 5xx, timeout ou erreur réseau encore présent après `RETRY_MAX_ATTEMPTS` tentatives, ou 429 non résolu. On mesure aussi le taux brut par catégorie : `http_429_rate = réponses 429 / tentatives HTTP`, de même pour 5xx et timeouts, ainsi que `retries_total`. `degraded` si `api_error_rate > API_ERROR_RATE_MAX` (un taux égal à 0,10 passe). | `API_ERROR_RATE_WARN = 0.02` (avertissement seulement) ; `API_ERROR_RATE_MAX = 0.10` (sinon `degraded`) ; `HTTP_429_RATE_WARN = 0.01` (avertissement seulement) |
| M19 | Nouveaux combats et doublons | P1 | J0, MVP | Sur les entrées retenues vues dans le passage : `battles_new` (insérées), `battles_dup_intra_run` (vues dans deux logs du même passage), `battles_dup_prev_runs` (déjà en base). `dup_rate = (intra + prev) / entrées retenues vues`. `cross_seen_rate = combats du passage vus des deux côtés / battles_new` : c'est le recouvrement entre joueurs. Un `dup_rate` élevé est **normal** et ne signale pas d'erreur. La seule cible stricte est M12. | Pas de seuil bloquant ; suivi de la tendance |
| M20 | Trous probables et combats manqués estimés | P1 | J0, MVP | Pour chaque joueur lu avec succès, soit `L` = `last_battle_time_seen` (dernier combat de tout mode vu lors d'une lecture précédente réussie), `n` = nombre d'entrées du log, `t_old` / `t_new` = entrées la plus ancienne et la plus récente. **Log plein** : `n ≥ BATTLELOG_CAPACITY`. **Recouvrement** : au moins une entrée a `battle_time ≤ L`. **Trou probable** : log plein, sans recouvrement, et `L` connu. Combats manqués estimés pour ce joueur : `max(0, (t_old − L) × (n − 1) / (t_new − t_old)) × part_pol`, où `part_pol` = part d'entrées retenues dans son log. `missed_battles_est` = somme sur les joueurs. **Cas dégénéré `t_new = t_old` (D23)** : toutes les entrées ont le même horodatage, la cadence ne peut pas être estimée. Si les conditions du trou probable sont remplies, le joueur est **compté en trou** (`players_gap_probable`) mais son estimation de combats manqués vaut **0** (pas de division par zéro). Si `battles_new + missed_battles_est = 0`, le taux de combats manqués vaut 0. `degraded` si `players_gap_probable / joueurs lus > GAP_PLAYER_RATE_MAX` ou si le taux de combats manqués `> MISSED_BATTLE_RATE_MAX` (l'égalité passe). Un joueur non lu à un passage (erreur) est rattrapé au passage suivant par la même règle. Les joueurs nouveaux dans le classement (`L` inconnu) sont comptés en `players_new` et non en trou. | `BATTLELOG_CAPACITY = 25` [J0] ; `GAP_PLAYER_RATE_MAX = 0.05` (joueurs en trou / joueurs lus) ; `MISSED_BATTLE_RATE_MAX = 0.03` (`missed_est / (battles_new + missed_est)`) |
| M21 | Statut du passage et signalement | P1, P4 | MVP | `running` à l'ouverture (la ligne est écrite **avant** les appels). En fin de passage, le statut se calcule à partir des métriques **et** d'une éventuelle cause fatale hors métriques (D23). **Causes `fatal` hors métriques**, qui donnent `failed` quelles que soient les métriques : (1) classement illisible après retries (M1) ; (2) réponse 403 (M5) ; (3) coupe-circuit déclenché (M5) ; (4) passage non terminé après `RUN_TIMEOUT_MIN`. **Cause `failed` issue d'une métrique** : `db_size_pct ≥ DB_SIZE_FAIL_RATIO` (M25). Sinon `degraded` si au moins une borne `degraded` du §4.6 est franchie. Sinon `ok`. Les seuils « avertissement seulement » du §4.6 ne changent jamais le statut. Une ligne restée `running` au passage suivant devient `abandoned`. **Signalement** : `failed` → code de sortie non nul, donc workflow en échec et notification GitHub. `degraded` → annotation `::warning::` dans le workflow et ligne dans l'agrégat quotidien. Aucun trou n'est silencieux. | `RUN_TIMEOUT_MIN = 30` |
| M22 | Retard du cron et passages manqués | P1, P4 | J0, MVP | `cron_delay_s = started_at − scheduled_at`, où `scheduled_at` est le dernier créneau de `COLLECT_CRON` antérieur ou égal à `started_at`. Un **créneau manqué** est un créneau sans passage démarré dans les `COLLECT_SLOT_TOLERANCE_MIN` qui suivent. Il est détecté par le passage suivant et par l'agrégat quotidien. Un **trou de calendrier** est un écart de plus de `COLLECT_MAX_GAP_H` entre deux passages `ok` ou `degraded` consécutifs. | `CRON_DELAY_WARN_MIN = 60` ; `COLLECT_SLOT_TOLERANCE_MIN = 120` ; `COLLECT_MAX_GAP_H = 8` |
| M23 | Durée, minutes Actions, distribution par joueur | P4, P1 | J0, MVP | `duration_s = finished_at − started_at` (temps du script). **Durée du job (D20)** = `job_finished_at − job_started_at`. `job_started_at` est relevé par la première étape du job, `job_finished_at` est écrit par la **dernière étape du workflow, exécutée en `if: always()`** (donc même si le script a échoué), sans appel à l'API. C'est la **base des minutes facturables** : minutes d'un job = durée du job arrondie à la minute supérieure. Minutes facturables projetées sur un mois = Σ des minutes de job sur 7 jours glissants × 30/7. Une ligne dont `job_finished_at` est vide (job interrompu avant l'étape finale) n'a pas de durée de job : elle n'est pas estimée, et le nombre de ces lignes est reporté avec la projection. En J0, les mêmes deux horodatages sont publiés dans les informations du job sur `j0-results`. On mesure aussi la distribution des combats retenus par joueur et par jour UTC (p50, p90, p99, max), en entrée de M6. | `RUN_DURATION_WARN_MIN = 15` ; `ACTIONS_MINUTES_MONTHLY_BUDGET = 2000` ; `ACTIONS_MINUTES_WARN_RATIO = 0.75` |
| M24 | Rotation du classement | P1, P3 | J0, MVP | `players_entered` / `players_left` = tags présents dans le classement de ce passage et absents du précédent, ou l'inverse. Les combats joués par un sortant depuis sa dernière lecture sont perdus : on les compte comme limite d'échantillonnage, pas comme trou. | Pas de seuil ; mesuré en J0 |
| M25 | Taille de la base et quota | P4 | J0, MVP | Après l'upsert : `db_size_bytes = pg_database_size(current_database())`, `db_size_pct = db_size_bytes / DB_QUOTA_BYTES`. Croissance moyenne sur 7 jours glissants. `days_to_warn = (DB_SIZE_WARN_RATIO × quota − taille) / croissance quotidienne`. Si `db_size_pct ≥ DB_SIZE_WARN_RATIO` (l'égalité compte), chaque passage est `degraded` jusqu'à décision de l'humain (Q6). Si `db_size_pct ≥ DB_SIZE_FAIL_RATIO`, le passage est `failed` **avant** l'écriture. | `DB_QUOTA_BYTES = 500 000 000` ; `DB_SIZE_WARN_RATIO = 0.70` ; `DB_SIZE_FAIL_RATIO = 0.90` ; `DB_DAYS_TO_WARN_MIN = 30` (avertissement seulement) |
| M26 | Agrégat de qualité quotidien | P1 | MVP | Par jour UTC : passages attendus (`24 / COLLECT_INTERVAL_H`), puis passages `ok`, `degraded`, `failed`, `abandoned` et créneaux manqués ; couverture min et moyenne ; taux de joueurs en trou ; `missed_battles_est` et taux de combats manqués ; combats nouveaux par **jour de combat** et par **jour de collecte** ; `quasi_duplicates` ; `merge_conflicts` ; taille de la base et `days_to_warn` ; minutes Actions projetées. Le jour est **valide** si : au moins `COLLECT_RUNS_PER_DAY_MIN` passages `ok`, aucun trou de calendrier, couverture ≥ `COVERAGE_MIN` à chaque passage, taux de trous ≤ `GAP_PLAYER_RATE_MAX`, taux de manqués ≤ `MISSED_BATTLE_RATE_MAX`, `quasi_duplicates = 0`. Le résultat est écrit, une ligne par jour, dans la table **`quality_daily`** (§5.1), avec `is_valid` et la liste des critères non remplis (`reasons`). | Clés ci-dessus ; produit par `python -m tracker.quality` |

### 4.6 Bornes des seuils et effet sur le statut (D23)

Toutes les comparaisons sont faites sur les valeurs exactes, sans arrondi. Les bornes ci-dessous sont **les seules** qui changent le statut d'un passage (M21).

| Règle | Condition | Effet |
|---|---|---|
| M1 | `ranking_size < RANKING_MIN_SIZE` | `degraded` |
| M12 | `quasi_duplicates > 0` | `degraded` |
| M17 | `coverage < COVERAGE_MIN` | `degraded` |
| M18 | `api_error_rate > API_ERROR_RATE_MAX` (404 exclus des échecs) | `degraded` |
| M20 | `players_gap_probable / joueurs lus > GAP_PLAYER_RATE_MAX` | `degraded` |
| M20 | `missed_battles_est / (battles_new + missed_battles_est) > MISSED_BATTLE_RATE_MAX` | `degraded` |
| M25 | `db_size_pct ≥ DB_SIZE_WARN_RATIO` | `degraded` |
| M25 | `db_size_pct ≥ DB_SIZE_FAIL_RATIO` | `failed`, avant l'écriture |
| M21 | cause `fatal` hors métriques (classement illisible, 403, coupe-circuit, dépassement de `RUN_TIMEOUT_MIN`) | `failed` |

**Seuils « avertissement seulement »** : ils produisent une annotation `::warning::` et une mention dans `notes` ou dans l'agrégat quotidien, mais **ne changent pas le statut** du passage ni la validité du jour (M26).

| Clé | Règle | Condition d'avertissement |
|---|---|---|
| `COVERAGE_TARGET` | M17 | `coverage < COVERAGE_TARGET` |
| `API_ERROR_RATE_WARN` | M18 | `api_error_rate > API_ERROR_RATE_WARN` |
| `HTTP_429_RATE_WARN` | M18 | `http_429_rate > HTTP_429_RATE_WARN` |
| `CRON_DELAY_WARN_MIN` | M22 | `cron_delay_s > CRON_DELAY_WARN_MIN × 60` |
| `RUN_DURATION_WARN_MIN` | M23 | `duration_s > RUN_DURATION_WARN_MIN × 60` |
| `ACTIONS_MINUTES_WARN_RATIO` | M23 | minutes projetées `> ACTIONS_MINUTES_WARN_RATIO × ACTIONS_MINUTES_MONTHLY_BUDGET` |
| `DB_DAYS_TO_WARN_MIN` | M25 | `days_to_warn < DB_DAYS_TO_WARN_MIN` |
| `ARCHIVE_DAILY_WARN_MB` | M16 | archive du jour `> ARCHIVE_DAILY_WARN_MB` Mo |

---

## 5. Modèle de données logique (D6)

Le schéma physique (types exacts, index, RLS) revient au game-architect. Ce modèle fixe le **contenu**. Depuis la v1.1 (complétée en v1.2 : `COLLATE "C"`, `job_finished_at`), il est aligné sur la migration `supabase/migrations/20261112000000_mvp_schema.sql`. Chaque colonne est donnée avec le type retenu par la migration.

### 5.1 Tables

**`battles`**, une ligne par combat retenu et dédupliqué :

| Colonne | Type (migration) | Règle |
|---|---|---|
| `battle_id` | `bigint`, clé primaire | M9 |
| `battle_time` | `timestamptz`, non nul, indexé | M8 |
| `battle_type` | `text`, non nul : valeur **brute** du champ `type` de l'API, sans code ni changement de casse (D14) | M7, M9 |
| `tag_a`, `tag_b` | `text COLLATE "C"`, non nul (≈ 9–10 caractères) ; contrainte `tag_a < tag_b`, qui suit l'ordre des octets ASCII (D19) | M8 |
| `crowns_a`, `crowns_b` | `smallint`, non nul | |
| `winner` | `smallint`, non nul : 0 = égalité, 1 = a, 2 = b ; contrainte de cohérence avec les couronnes | M8 |
| `deck_a`, `deck_b` | `integer[]`, non nul, contrainte `cardinality = 8`, triés par ordre croissant | M8 |
| `deck_hash_a`, `deck_hash_b` | `bigint`, non nul | M13 |
| `levels_a`, `levels_b` | `bigint` (5 bits × 8), vide si inconnu | M14 |
| `variants_a`, `variants_b` | `integer` (2 bits × 8), vide si inconnu | M14 |
| `tower_a`, `tower_b` | `integer`, vide si absent [J0] | |
| `rank_a`, `rank_b` | `smallint`, vide si hors classement | M10, M15 |
| `seen_by_a`, `seen_by_b` | `boolean`, non nul, défaut `false` | M10 |
| `first_run_id` | `integer`, non nul → `collection_runs` | |

Index : la clé primaire et un index sur `battle_time` (lectures par jour, fenêtre de M12). Pas d'index sur `(tag_a, tag_b)` : M12 restreint d'abord la recherche par `battle_time`.

**`players`** (table technique, aucune donnée de profil, cf. anti-objectif « pas de suivi de joueurs pour eux-mêmes ») : `tag` (`text COLLATE "C"`, clé primaire, D19), `last_battle_time_seen` (M20, tout mode), `last_fetch_run_id`, `first_seen_run_id` (→ `collection_runs`). **Pas de nom**, ni de clan, ni de trophées.

**`player_rankings`** : `run_id` (→ `collection_runs`), `rank` (`smallint`), `tag` (`text COLLATE "C"`, D19), `rating` (`integer`, score Path of Legends [J0]) ; clé primaire `(run_id, rank)`.

**`collection_runs`**, une ligne par passage : `run_id` (identité), `trigger` (`schedule` ou `manual`), `scheduled_at`, `started_at`, `finished_at`, `status` (M21, défaut `running`), `git_sha`, `config_hash` (hash des valeurs de config, pour P2), `season_id` [J0], `ranking_size`, `players_targeted`, `players_ok`, `players_404`, `players_error`, `players_new`, `players_entered`, `players_left`, `players_log_full`, `players_gap_probable`, `requests_total`, `http_attempts`, `http_429`, `http_5xx`, `http_timeout`, `retries_total`, `entries_seen` (tous modes), `rejected_other_mode`, `rejected_not_1v1`, `rejected_malformed`, `retained_seen`, `battles_new`, `battles_dup_intra_run`, `battles_dup_prev_runs`, `cross_seen`, `merge_conflicts`, `quasi_duplicates`, `missed_battles_est` (réel), `cron_delay_s`, `duration_s` (réel), `db_size_bytes`, `db_size_pct`, `archive_ref`, `archive_bytes`, puis quatre colonnes de rapprochement avec GitHub Actions (D14, D20), exigées par le critère « aucun trou non signalé » du §9.2 et par M23 :
- `gh_run_id` (`bigint`) : identifiant de l'exécution du workflow (`GITHUB_RUN_ID`) ;
- `gh_run_attempt` (`smallint`) : numéro de la tentative (`GITHUB_RUN_ATTEMPT`), pour distinguer une relance ;
- `job_started_at` (`timestamptz`) : début du job, relevé à sa première étape. Il sépare le retard du cron (`job_started_at − scheduled_at`) du temps d'installation (`started_at − job_started_at`), pour M22 et M23 ;
- `job_finished_at` (`timestamptz`, D20) : fin du job, écrite sur la ligne `(gh_run_id, gh_run_attempt)` par la **dernière étape `if: always()`** du workflow. Durée du job = `job_finished_at − job_started_at`, base des minutes facturables de M23. Vide si le job s'est interrompu avant cette étape.

et enfin `notes` (`jsonb`, non nul, défaut `{}` : répartition des `type` ignorés, distribution M23, messages d'erreur résumés). Les taux de M17 et M18 (`coverage`, `api_error_rate`, `http_429_rate`…) ne sont pas stockés : ils se recalculent à partir des compteurs.

**`quality_daily`** (M26, D14), une ligne par jour UTC, écrite par `python -m tracker.quality`. C'est une table et non une vue, car les créneaux manqués et `days_to_warn` se calculent en Python. Colonnes : `day` (`date`, clé primaire), `runs_expected`, `runs_ok`, `runs_degraded`, `runs_failed`, `runs_abandoned`, `slots_missed`, `calendar_gaps` (écarts > `COLLECT_MAX_GAP_H`), `coverage_min`, `coverage_avg`, `gap_player_rate`, `missed_battles_est`, `missed_battle_rate`, `battles_by_battle_day`, `battles_by_collect_day`, `quasi_duplicates`, `merge_conflicts`, `db_size_bytes`, `days_to_warn`, `actions_minutes_projected`, `is_valid`, `reasons` (`jsonb` : critères M26 non remplis), `computed_at`.

**Accès** : RLS activée sur les 5 tables. Le futur rôle de lecture du site (v0.4) lit seulement `battles`, `player_rankings`, `collection_runs` et `quality_daily` ; `players` reste fermée. Les écritures passent par le seul secret `SUPABASE_DB_URL` (D16).

### 5.2 Taille par combat (mesurée sur un Postgres local ; à remesurer en J0-10, puis au premier jour du MVP)

Mesure de l'architecte (D14) : 20 000 lignes synthétiques dans `battles`, avec le schéma de la migration, des `battle_id` **aléatoires** (comme un hash), la clé primaire et l'index sur `battle_time`.

| Élément | Octets par combat |
|---|---|
| Tas (ligne, en-têtes, alignement, remplissage des pages) | ≈ 260 |
| Index : clé primaire `battle_id` et index `battle_time` | ≈ 83 |
| **Total mesuré** | **≈ 343** |

La v1 estimait ≈ 300 o (250 de ligne + 50 d'index). L'écart vient surtout des index : une clé primaire aléatoire remplit moins bien les pages du B-tree. Le chiffre réel dépend aussi de la longueur réelle des tags et du nombre de colonnes vides : J0-10 le remesure sur le volume J0-5.

Volume journalier. Hypothèse : 1 000 joueurs × *b* combats Path of Legends par jour, dont une part *f* avec les deux joueurs dans le Top 1000. Combats uniques ≈ 1 000 × *b* × (1 − *f*/2). Autres tables : `player_rankings` = 4 000 lignes/jour × ≈ 80 o (estimation, index compris) ≈ 0,3 Mo ; `collection_runs`, `players` et `quality_daily` < 0,05 Mo/jour.

| Scénario | *b* | *f* | Combats uniques/jour | `battles`/jour (× 343 o) | + autres tables | Total/jour | Jours avant 70 % (350 Mo) |
|---|---|---|---|---|---|---|---|
| Bas | 6 | 0,3 | ≈ 5 100 | ≈ 1,75 Mo | ≈ 0,35 Mo | ≈ 2,1 Mo | ≈ 170 |
| **Central** | 12 | 0,4 | ≈ 9 600 | ≈ 3,3 Mo | ≈ 0,35 Mo | **≈ 3,65 Mo** | **≈ 95** |
| Haut | 25 | 0,4 | ≈ 20 000 | ≈ 6,9 Mo | ≈ 0,35 Mo | ≈ 7,2 Mo | ≈ 50 |

**Fourchette : ≈ 50 à 170 jours avant 70 %, scénario central ≈ 95 jours (D15).** Le scénario central est juste au-dessus du seuil go de J0-10 (≥ 90 jours, D8) : Q6 (rétention ou passage en Pro) devient bloquante avant le MVP si la mesure J0 donne moins de 90 jours. La part du quota déjà occupée par les schémas système de Supabase est [J0] et réduit d'autant la marge.

### 5.3 Archive brute (M16)
**MVP.** Un combat brut fait environ 3 à 5 Ko de JSON (les URL d'icônes, répétitives, se compressent bien). Après gzip, on compte environ 0,3 à 0,5 Ko par combat. Pour le scénario central, cela donne **≈ 3 à 5 Mo/jour**, soit ≈ 100 à 150 Mo/mois [J0], publiés dans les releases mensuelles `archive-AAAA-MM` (D9). Archiver les logs complets de 1 000 joueurs coûterait environ 8 Mo compressés par passage (≈ 1 Go/mois) : c'est écarté pour le MVP.

**J0 (D17).** La sonde archive au contraire les **logs complets** : pages de classement et battlelogs bruts de chaque passage, ≈ 8 Mo par passage, soit ≈ 400 Mo pour les 48 passages, dans les assets de la release `j0-probe`. Ce coût ponctuel permet le rejeu, l'inventaire des champs (J0-3), la mesure de l'archive M16 par recompression des seuls combats nouveaux (J0-11) et la vérification du déterminisme (§9.1). La release est supprimable après J0.

---

## 6. Critères de réussite d'un passage et d'un jour (remplace « victoire / défaite / score »)
- **Passage :** statut `ok`, `degraded` ou `failed` selon M21.
- **Jour :** valide ou invalide selon M26.
- **Jalon MVP :** 7 jours valides consécutifs (§9.2).

## 7. Progression (remplace « progression et difficulté »)
J0 tranche les points [J0] et fixe `COLLECT_INTERVAL_H`, `BATTLELOG_CAPACITY`, `RETAINED_BATTLE_TYPES`, `MAX_REQUESTS_PER_SECOND` et `DEDUP_TIME_TOLERANCE_S`. La spec passe ensuite en version 2 avec les valeurs mesurées. Le MVP fait tourner la collecte réelle sur Supabase jusqu'à 7 jours valides consécutifs.

---

## 8. J0 — Mesures exigées (rapport `docs/qa/FAISABILITE.md`)

**Protocole.** Workflow de sonde (`workflow_dispatch`, puis cron temporaire) sur le Top 1000 complet, **toutes les heures pendant 48 h**, soit 48 passages et ≈ 48 000 appels. Supabase n'est pas requis en J0. **Destinations (D17)** : les **mesures** de chaque passage (résumé aux noms de colonnes de `collection_runs`, informations du job, observations par joueur) sont commitées sur la branche orpheline **`j0-results`**, lisible sans jeton par le QA. L'**archive brute complète** (pages de classement et battlelogs complets, ≈ 8 Mo par passage, §5.3) va dans les assets de la release **`j0-probe`**. Les indicateurs inter-passages (M19 `battles_dup_prev_runs`, M20, M22, M24, cadences simulées) sont calculés après coup sur l'ensemble des passages publiés. Les cadences de 2, 3, 4 et 6 h sont **simulées** en ne gardant qu'un sous-ensemble des passages horaires (par exemple 0 h, 6 h, 12 h, 18 h). On mesure ainsi ce qu'une cadence donnée aurait manqué. Coût estimé : 48 × ≈ 3 min ≈ 150 min Actions.

| # | Question à trancher | Mesure | Go | Go sous condition | No-go |
|---|---|---|---|---|---|
| J0-1 | Accès API depuis un runner GitHub via le proxy | Taux de réponses 2xx sur toutes les tentatives | ≥ 99 % et 0 réponse 403 | 95–99 % (ajuster M4/M5) | < 95 % ou 403 persistant → escalade au director (P4 en jeu) |
| J0-2 | Classement Path of Legends lisible jusqu'à 1 000 | Taille obtenue, nombre de pages, champs, durée | 1 000 joueurs en ≤ 10 appels | 900–999 joueurs (`RANKING_MIN_SIZE`) | Endpoint indisponible |
| J0-3 | Contenu du battlelog | `BATTLELOG_CAPACITY` observée, valeur de `type` Path of Legends, part des combats retenus, valeur de `rejected_not_1v1` (attendue ≈ 0, D18) et répartition des `type` en `rejected_other_mode`, répartition des causes de `rejected_malformed` (dont `crowns` absent, combat contre soi-même, `team`/`opponent` non liste, D21), présence de `crowns` quand il vaut 0, champs des cartes (niveau, évolution, héros, tour) | Tous les champs de M7, M8, M14 identifiés | Niveaux ou variantes absents (colonnes laissées vides) | Pas de cartes ou pas de tags |
| J0-4 | **Fréquence suffisante ?** | Taux de joueurs en trou et taux de combats manqués (M20) par cadence simulée | À 6 h : taux de trous ≤ 5 % **et** taux de manqués ≤ 3 % | Seuils atteints seulement à 3 ou 4 h, avec des minutes Actions dans le budget (J0-8) → `COLLECT_INTERVAL_H` réduit | Seuils non atteints même à 2 h → décision du director (perte documentée ou autre source) |
| J0-5 | **Volume réel** | Combats Path of Legends uniques par jour ; distribution par joueur et par jour (p50/p90/p99/max) | Mesuré sur 2 jours complets | — | — |
| J0-6 | **Recouvrement entre joueurs et déduplication** | `cross_seen_rate` ; distribution de Δt de `battleTime` entre les deux côtés ; couronnes en miroir ; `merge_conflicts` | Δt = 0 dans ≥ 99,9 % des cas et 0 conflit → M9 tel quel | Δt non nul mais borné (p99,9 ≤ 60 s) → `DEDUP_TIME_TOLERANCE_S` | Δt non borné ou decks incohérents → refonte de M9 |
| J0-7 | **Durée d'une collecte** | p50 et p95 de `duration_s` et de la durée du job (`job_finished_at − job_started_at`, M23) ; taux de 429 au débit configuré | p95 du job ≤ 10 min, 429 ≤ 1 % | p95 ≤ 15 min | > 30 min |
| J0-8 | **Minutes Actions** (repo privé, Q7) | Projection mensuelle à la cadence retenue | ≤ 1 500 min/mois (75 % de 2 000) | 1 500–2 000 → repo public ou cadence revue (décision de l'humain) | > 2 000 sans alternative |
| J0-9 | **Retard réel du cron** | p50, p95 et max de `cron_delay_s` ; créneaux manqués sur 48 h | p95 ≤ 30 min, 0 créneau manqué | p95 ≤ 60 min ou 1 créneau manqué | Créneaux manqués > 5 % |
| J0-10 | **Taille de la base** | Octets par combat mesurés (`pg_column_size` et taille des index sur un Postgres de test, ou sur Supabase si le projet existe ; sinon calcul §5.2 sur le volume J0-5) ; jours avant 70 % | ≥ 90 jours avant 70 % | 30–90 jours → la question Q6 (rétention ou Pro) devient bloquante avant le MVP | < 30 jours |
| J0-11 | Archive brute | Mo compressés par jour de l'archive M16 du MVP, obtenus en recompressant les seuls combats nouveaux, le classement et le manifeste extraits de l'archive complète `j0-probe` | ≤ 5 Mo/jour | 5–10 Mo/jour | > 10 Mo/jour → revoir le contenu de l'archive |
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
- [ ] Les mesures des passages sont lisibles sur la branche `j0-results` et l'archive complète de chaque passage figure dans la release `j0-probe` (D17), ou l'écart est documenté.
- [ ] Sur les données J0, recalculer `battle_id` deux fois à partir des réponses archivées dans `j0-probe` donne exactement les mêmes ids que ceux publiés sur `j0-results` (déterminisme, P2).
- [ ] Un test unitaire vérifie que la chaîne hachée par M9 pour l'exemple de la spec vaut exactement `v1|2026-11-10T18:32:45Z|pathOfLegend|#20RJ8YQ|#9CQ2U8LG`, quel que soit l'ordre des deux tags en entrée.
- [ ] `rejected_not_1v1` est reporté sur les 48 passages. S'il n'est pas ≈ 0, les entrées concernées sont décrites dans le rapport (D18).
- [ ] Le rapport dit si l'API omet `crowns` quand il vaut 0, avec le nombre d'entrées `rejected_malformed` pour `crowns` absent sur les 48 passages (D21).
- [ ] Des tests unitaires classent en `rejected_malformed` : une entrée sans `crowns` entier, un combat dont les deux tags normalisés sont égaux, une entrée dont `team` ou `opponent` n'est pas une liste (D21).
- [ ] Un test unitaire vérifie qu'aucune attente de backoff ne dépasse `RETRY_BACKOFF_MAX_S`, jitter compris, y compris avec une base ou un nombre de tentatives augmentés (D22).
- [ ] Un test unitaire vérifie que le seau de M4 n'autorise aucune rafale : deux départs consécutifs sont séparés d'au moins `1 / MAX_REQUESTS_PER_SECOND` s, y compris au premier appel après une période d'inactivité (D22).
- [ ] Un test unitaire vérifie que le coupe-circuit ne se déclenche pas sur des échecs survenus après les `ABORT_MIN_CALLS` premiers appels (D22).
- [ ] Chaque passage de sonde publie `job_started_at` et `job_finished_at` sur `j0-results` (D20).

### 9.2 MVP — Collecte fiable
Périmètre : toutes les règles M1–M26 (M6 en clé seulement), tables `battles`, `players`, `player_rankings`, `collection_runs`, `quality_daily`, archive brute (releases `archive-AAAA-MM`).

- [ ] **7 jours UTC consécutifs valides** au sens de M26 : chacun compte ≥ 4 passages `ok` et aucun écart de plus de 8 h entre deux passages réussis.
- [ ] **0 doublon** : `quasi_duplicates = 0` et `merge_conflicts = 0` sur l'ensemble des 7 jours. Une requête du QA indépendante du code (même paire, même type, mêmes decks, \|Δt\| ≤ 120 s) renvoie 0 ligne.
- [ ] **Couverture ≥ 90 %** à chaque passage des 7 jours. La couverture moyenne et la couverture minimale sont reportées.
- [ ] **Aucun trou non signalé** : chaque créneau manqué, chaque passage `degraded`, `failed` ou `abandoned` et chaque joueur en trou probable apparaît dans `collection_runs` ou dans l'agrégat quotidien. Le QA confronte la liste des exécutions du workflow GitHub aux lignes de `collection_runs`, par `(gh_run_id, gh_run_attempt)` : aucune exécution sans ligne, aucune ligne sans exécution.
- [ ] Taux de joueurs en trou ≤ 5 % et taux de combats manqués estimé ≤ 3 % chaque jour.
- [ ] **Idempotence** : relancer manuellement un passage juste après un autre insère seulement les combats réellement nouveaux, et une réinjection des mêmes réponses archivées insère 0 ligne.
- [ ] **Reproductibilité (P1, P2)** : la reconstruction de `battles` depuis l'archive brute d'au moins un jour donne exactement le même ensemble de `battle_id` et les mêmes valeurs de colonnes.
- [ ] Orientation canonique vérifiée sur un échantillon de 50 combats : `tag_a < tag_b`, `winner` cohérent avec les couronnes, decks de 8 ids triés.
- [ ] Seuls les combats de `RETAINED_BATTLE_TYPES` en 1v1 sont en base. Les entrées ignorées sont comptées, avec la répartition par type.
- [ ] `db_size_bytes` est renseigné à chaque passage. La projection `days_to_warn` est publiée chaque jour. Un test montre qu'à 70 % exactement et au-dessus le passage passe en `degraded`, et qu'à 90 % il passe en `failed` sans rien écrire dans `battles`.
- [ ] **Bornes du §4.6** : des tests du calcul de statut vérifient chaque borne à la valeur exacte du seuil (`coverage = 0.90` → pas `degraded` ; `api_error_rate = 0.10` → pas `degraded` ; `db_size_pct = 0.70` → `degraded`), qu'un passage avec 404 seulement a `api_error_rate = 0`, que chaque cause `fatal` donne `failed`, et que les seuils « avertissement seulement » ne changent jamais le statut (D23).
- [ ] Un test vérifie le cas `t_new = t_old` de M20 : joueur compté en trou, estimation 0, aucune erreur (D23).
- [ ] Chaque ligne de `collection_runs` ayant un `gh_run_id` a un `job_finished_at` renseigné, ou l'absence est expliquée. Les minutes Actions reportées sont calculées depuis `job_finished_at − job_started_at` (D20).
- [ ] La migration déclare `COLLATE "C"` sur `battles.tag_a`, `battles.tag_b`, `players.tag` et `player_rankings.tag`, et un couple de tags où l'ordre ASCII diffère de l'ordre linguistique (par ex. `#a` / `#B`) est accepté ou rejeté par `tag_a < tag_b` exactement comme par `tracker/ids.py` (D19).
- [ ] Les minutes Actions consommées sur les 7 jours sont reportées, avec leur projection mensuelle.
- [ ] La table `players` ne contient ni nom ni autre donnée de profil.

### Plus tard
- **v0.2 :** usage et winrate par carte et par segment, plafond M6 appliqué, moyennes 3/7/14 j, signaux RISING/FALLING/ANOMALY avec échantillon minimal, snapshot JSON, rapport Claude.
- **v0.3 :** archétypes et variantes de deck à partir de `deck_hash` et des variantes, co-occurrence P(B|A), NEW_DECK_EMERGING, alertes Discord.
- **v0.4 :** site Next.js sur Vercel, en lecture seule sur Supabase (RLS).
- **v1 :** prédiction J+7 et backtest sur ≥ 4 semaines.

---

## 10. Questions ouvertes
1. ~~**Destination de l'archive brute** (M16, D6)~~ — **fermée en v1.1** : releases mensuelles `archive-AAAA-MM` au MVP (D9), archive complète dans la release `j0-probe` en J0 (D17).
2. **Joueurs sortants** (M24) : faut-il relire une dernière fois les joueurs sortis du Top 1000 depuis le passage précédent, pour récupérer leurs derniers combats ? C'est un coût de quelques dizaines d'appels. Par défaut : non, on mesure seulement en J0.
3. **Début de saison** : si le classement compte moins de 900 joueurs pendant plusieurs jours, ces jours comptent-ils pour les 7 jours du MVP ? Par défaut : non (passages `degraded`).
4. **Niveaux en Path of Legends** : les niveaux sont-ils plafonnés ou normalisés dans ce mode ? S'ils le sont, M14 n'apporte rien et peut être retiré. [J0]
5. **Rang au moment du combat** (M15) : l'approximation par le rang du passage (au plus 6 h d'écart) est-elle acceptable pour la segmentation en v0.2 ? Par défaut : oui, documentée dans le snapshot.
6. **404 et coupe-circuit** (M5) : D23 exclut les 404 des échecs de `api_error_rate` (M18), mais ne dit rien du coupe-circuit. Par cohérence, la valeur par défaut proposée est que les 404 ne comptent pas non plus comme échecs pour le coupe-circuit. À confirmer par le director et à vérifier dans le code.
7. **`crowns` omis à 0** (M7, D21) [J0] : si J0-3 montre que l'API omet `crowns` quand il vaut 0, faut-il lire l'absence comme 0 (contraire à D21 tel qu'écrit) ? Décision du director en revue de J0.

## 11. Journal des modifications
| Version | Date | Changement | Raison | Décision liée |
|---------|------|------------|--------|---------------|
| 1 | 2026-11-12 | Création : sources, combat retenu, identifiant et déduplication, modèle compact, règles de collecte, métriques de qualité M1–M26, mesures J0 avec seuils go/no-go, critères d'acceptation J0 et MVP | Lot L2, cadrage J0 et MVP | D1, D3, D4, D5, D6, Q3, Q4, Q6 |
| 1.1 | 2026-11-13 | M9 : format exact de la chaîne hachée (`battle_time` `AAAA-MM-JJTHH:MM:SSZ`, `type` brut, tags normalisés avec `#`) et exemple. M8 : ordre des tags = octets ASCII. M7 : ordre des tests, vrais 2v2 en `rejected_other_mode`, `rejected_not_1v1` garde-fou ≈ 0. M13 : clé `DECK_HASH_BYTES = 8` et exemple. M16, §5.3, §8 : archive mensuelle `archive-AAAA-MM` au MVP, logs complets dans la release `j0-probe` et mesures sur la branche `j0-results` en J0. §5.1 aligné sur la migration SQL : `battle_type` en `text` brut, `gh_run_id`, `gh_run_attempt` et `job_started_at` dans `collection_runs`, table `quality_daily` (M26), RLS. §5.2 : 343 o/combat mesurés, scénario central ≈ 95 jours avant 70 %, fourchette ≈ 50–170 jours. Critères §9.1 et §9.2 complétés. Question ouverte 1 fermée. | Lot L3b : intégrer les précisions de l'architecte (écarts du lot L3) | D9, D14, D15, D16, D17, D18 |
| 1.2 | 2026-11-13 | M8 et §5.1 : colonnes de tag (`battles.tag_a`/`tag_b`, `players.tag`, `player_rankings.tag`) en `text COLLATE "C"`, `tag_a < tag_b` en ordre des octets ASCII. M23 et §5.1 : `collection_runs.job_finished_at` (4e colonne de rapprochement, étape finale `if: always()`), durée du job = `job_finished_at − job_started_at`, base des minutes facturables. M7 (b, c) : `crowns` non entier, combat contre soi-même et `team`/`opponent` non liste → `rejected_malformed` ; point [J0] sur l'omission de `crowns` à 0. M4 : seau d'un seul jeton, sans rafale. M5 : plafond de backoff absolu (jitter puis plafond) ; coupe-circuit limité aux `ABORT_MIN_CALLS` premiers appels. M18 : 404 hors échecs. M20 : cas `t_new = t_old`. M21 : causes `fatal` hors métriques. Nouveau §4.6 : bornes explicites des seuils et liste des seuils « avertissement seulement ». §8 (J0-3, J0-7), §9.1 et §9.2 complétés. Questions ouvertes 6 et 7. | Lots L9 et L10 : écarts de l'implémentation et arbitrages du director | D19, D20, D21, D22, D23 |
