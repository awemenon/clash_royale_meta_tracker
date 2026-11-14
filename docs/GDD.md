# Clash Royale Meta Tracker — Spécification fonctionnelle (ex-GDD)

> Propriétaire unique : **game-designer** (seul à modifier ce fichier).
> Garant de son application : **director**.
> Découle de `docs/studio/VISION.md` (piliers P1–P4, anti-objectifs) et couvre en détail les jalons **J0 — Faisabilité** et **MVP — Collecte fiable** de `docs/studio/ROADMAP.md`.
> Adaptation D1 : ce fichier tient lieu de GDD. Les « mécaniques » `M…` sont des **règles et métriques chiffrées**.
> Version : **2.2** — 2026-11-14

## Changements v2.1 → v2.2

| # | Changement | Où | Décision |
|---|---|---|---|
| 1 | **Saison = du premier lundi du mois au premier lundi du mois suivant** (28 ou 35 jours), début à **08:00 UTC** ; un combat du premier lundi avant 08:00 UTC appartient à la saison précédente. | M27, Q11 (fermée), Q12 | D47, D49 |
| 2 | **Purge alignée sur les saisons** : une saison entière est purgée (`battles` et `player_rankings`) quand la suivante a `SEASON_PURGE_GRACE_DAYS = 7` jours [PROV], soit le lundi suivant le reset à 08:00 UTC ; jamais de purge partielle. La purge tourne au premier passage après 00:00 UTC **et** au premier passage qui suit un changement de coupure. Âge max en base : 42 j + au plus un intervalle de collecte. `RETENTION_DAYS = SEASON_MAX_DAYS + SEASON_PURGE_GRACE_DAYS = 35 + 7 = 42` n'est plus une règle de purge, seulement une borne de dimensionnement. | M27, §1, §2, §5.1, §7, §9.1, §9.2 | D47, D48, D49 |
| 3 | **Quota recalculé au pic de 42 j** : ≈ 261 Mo (52 %) au préliminaire, ≈ 193 Mo (39 %) au scénario bas, ≈ 337 Mo (67 %) au scénario haut, soit au-dessus de la cible de 60 % et sous le seuil de 70 %. Leviers chiffrés en §5.2 et Q9, règle inchangée. J0-10 : go si `R_max ≥ 42`. | §5.2, J0-10, Q9 | D47 |
| 4 | Garde v0.2.1 reformulée par saison : une saison non archivée n'est jamais purgée (appliquée à partir de v0.2.1). | M27, §9.4 | D46, D47 |
| 5 | **Jour valide à 3 h** : au moins 7 passages `ok` sur 8 (`COLLECT_SLOTS_MISSED_TOLERATED = 1`), écart max `COLLECT_MAX_GAP_H = (1 + tolérés) × I + tolérance / 60` = 7 h (4 h avec 0 toléré). Q8 fermée. | §4.7, M26, §9.2, Q3, Q8 | D45 |
| 6 | **Passage redondant** : un passage `schedule` dont le créneau est déjà honoré s'arrête à l'étape 0, sans appel API ni ligne `collection_runs`, avec `::notice::` ; le contrôle QA l'accepte. Cron GitHub de secours laissé à 6 h (`COLLECT_BACKUP_CRON`). Q10 fermée. | M3, §4.7, §9.2, Q10 | D45, D48 |
| 7 | Clé `notes.retention` : trace de la purge M27 (coupure, lignes supprimées, lignes gardées faute d'archive), écrite par le passage qui exécute la purge. | M27, §5.1 | D47, D48 |
| 8 | Q11 (saison de 5 semaines) fermée par la purge par saison ; Q12 ajoutée (confirmation de l'heure du reset par observation). | §10 | D47, D49 |

## Changements v2.0 → v2.1

| # | Changement | Où | Décision |
|---|---|---|---|
| 1 | **Conservation en base = une saison** : `RETENTION_DAYS = 35` [PROV] au lieu de 60 (une saison ≈ 1 mois + marge pour l'archivage de fin de saison). Régime stable préliminaire ≈ 220 Mo (44 %), sous `RETENTION_TARGET_RATIO`. | M27, §1, §5.2, §8 J0-10, §9.1, Q9 | D46 |
| 2 | **Archivage de saison** : jalon ultérieur v0.2.1, hors MVP ; contrainte posée sur M27 une fois ce jalon en place. | §9.4, Plus tard, Q11 | D46 |

## Changements v1.2 → v2.0

| # | Changement | Où | Décision |
|---|---|---|---|
| 1 | **Déduplication tolérante ±2 s** : deux observations d'un même `(type, tag_a, tag_b)` dont les `battleTime` diffèrent d'au plus `DEDUP_TIME_TOLERANCE_S = 2` s sont le même combat. Heure retenue = la plus ancienne du passage qui crée la ligne. `battle_id` stable : recherche par clé primaire des 5 identifiants candidats avant toute création. Critères pour L33. | M9, M11, M12, M19, §8 J0-6, §9.3 | D39 |
| 2 | **Cadence 3 h provisoire** (`COLLECT_CRON = "17 */3 * * *"`), avec les seuils dérivés par formule : 8 passages attendus, tolérance de créneau 60 min, écart max 4 h, ≈ 720 min Actions/mois. | M3, nouveau §4.7, M22, M26, §9.2 | D44, D11, D33 |
| 3 | **Déclencheur externe** : un `workflow_dispatch` avec `inputs.trigger = schedule` est un passage planifié ; le cron GitHub n'est qu'un filet de secours. | M3, M22 | D38, D40 |
| 4 | **Conservation en base 60 jours provisoire** (`RETENTION_DAYS = 60`) : purge quotidienne des combats et des classements, agrégats et journal des passages conservés, combats trop anciens ignorés à la collecte. | Nouvelle M27, M25, §5 | D31, D44 |
| 5 | Calendrier : un passage n'honore qu'un créneau ; un passage `failed` ou manuel honore un créneau sans fermer d'écart ; écart encore ouvert jusqu'à `now` compté ; aucun écart avant le premier passage ; rejeux ignorés ; `scheduled_at` et `cron_delay_s` vides pour un passage manuel ; contrôle par passage dans `notes.calendar` en avertissement seulement. | M22, M26 | D26, D32, D34, D35 |
| 6 | M26 : couverture « à chaque passage » jugée sur les seuls passages `ok` et `degraded` ; quasi-doublons rattachés au jour de combat de la ligne la plus récente. | M26 | D26 |
| 7 | Classement partiel = illisible = `failed` ; tags en double lus une fois, `players_targeted` sur les tags distincts. | M1 | D27 |
| 8 | Causes `fatal` complétées (`missing_token`, `internal_error`), échéance de lecture dérivée de `RUN_TIMEOUT_MIN` avec réponses partielles, timeout du job (40 min) > `RUN_TIMEOUT_MIN`. | M21, §4.6 | D27, D29 |
| 9 | `players_new` = tags classés absents de `players` ; `cross_seen` compté dans le passage ; M25 mesurée avant (garde) et après l'upsert (valeur enregistrée). | M19, M20, M25 | D34 |
| 10 | Archive M16 : manifeste enrichi (`rank`, `rejected`, `times_n`, `t_old`, `t_new`, `battle_id`), `meta.http`, `meta.merge_conflicts_intra_run` ; rejeu décrit (`notes.replay_of`, `notes.replay_meta_missing`) ; M16 **précisée à la baisse** : les conflits de fusion avec des passages antérieurs ne sont pas reconstruits. | M16, §5.3 | D34, D35, D42 |
| 11 | Rejeux exclus de M22, M23 et M26. | M22, M23, M26 | D35, D42 |
| 12 | `BATTLELOG_CAPACITY = 30` (log plein = n ≥ 30) ; type `unknown` à identifier. | M7, M20, §8 J0-3 | D33 |
| 13 | J0 : métriques inter-passages à `null` dans `summary.json` ; `merge_conflicts` intra-passage seulement ; règles de verdict des cas à arbitrer ; passages cron-job.org traités comme planifiés par `probe analyze`. | §8 | D29, D32, D41 |
| 14 | `ROLLING_DAYS = 7` et `DAYS_PER_MONTH = 30` en config. | M23, M25 | D26 |
| 15 | Archivage minimal des saisons : noté hors périmètre MVP, à cadrer en v0.2. | §9.4 | D44, Q10 |

**Conventions**
- Les clés de configuration sont en `SCREAMING_SNAKE_CASE` et vivent dans `tracker/config.py` (D12). Toutes les valeurs ci-dessous sont des **valeurs de départ**.
- **[J0]** signale un point d'API ou un chiffre que l'on ne peut pas vérifier sans appel réel. Il est **à confirmer en J0** et doit être tranché dans `docs/qa/FAISABILITE.md`.
- **[PROV]** signale une valeur **provisoire** fixée par l'orientation de l'humain (D44) et **à confirmer en revue J0**, sur le rapport final (après la fin de la campagne T12, au plus tôt le 16/11). Les valeurs [PROV] et toutes les valeurs dérivées par formule (§4.7) changent ensemble si la revue J0 les modifie.
- Toutes les dates et heures sont en **UTC**. Le « jour » d'un combat est la date UTC de son `battleTime` (`DAY_BOUNDARY_TZ = "UTC"`).

---

## 1. Pitch
Un collecteur déterministe relève toutes les 3 h [PROV] les combats Path of Legends du Top 1000 mondial, les déduplique, et stocke une ligne compacte par combat pendant la saison Clash Royale en cours et les 7 premiers jours de la suivante [PROV] (42 jours au plus, plus un intervalle de collecte, D46, D47). Chaque passage mesure sa propre qualité et laisse une archive brute qui permet de tout reconstruire. Le but est de constituer un historique **fiable, sans trou non signalé et sans doublon**, base de toutes les statistiques futures.

- **Type :** outil d'analyse de données (pas un jeu, D1).
- **Plateforme :** GitHub Actions (collecte), déclenchée par un service externe (cron-job.org, D38) ; Supabase Postgres en offre gratuite (stockage, D31) ; archive brute hors base dans les GitHub Releases (D6, D9).
- **Public :** l'humain du projet. Aucune interface utilisateur avant v0.4.

## 2. Cycle de traitement (remplace la « boucle de gameplay »)
- **À chaque appel API :** requête limitée en débit, avec retries et backoff. Le résultat (succès, 404, erreur) est compté.
- **À chaque passage (toutes les 3 h [PROV]) :** classement → battlelogs des joueurs classés → filtre Path of Legends 1v1 → normalisation → identifiant de combat avec déduplication tolérante → upsert idempotent → archive brute → métriques de qualité dans `collection_runs`.
- **Chaque jour :** agrégat de qualité quotidien dans `quality_daily` (passages attendus et réalisés, couverture, trous probables, taille de la base, projection du quota), puis purge M27 au premier passage après 00:00 UTC ; en plus, au premier passage qui suit le changement de coupure (le lundi où la saison en cours atteint 7 jours, 08:00 UTC), purge de la saison précédente entière.
- **Sur le jalon :** J0 mesure et tranche les points [J0] et confirme les valeurs [PROV]. Le MVP accumule 7 jours consécutifs vérifiés par le QA.

---

## 3. Sources de données

| Source | Usage | Détails connus | À confirmer en J0 |
|---|---|---|---|
| API officielle Clash Royale, via le proxy RoyaleAPI | Toutes les lectures | Base `https://proxy.royaleapi.dev/v1`, équivalente à `https://api.clashroyale.com/v1`. Jeton Bearer `CR_API_TOKEN` créé pour l'IP du proxy (Q5). Premier passage réel : 1 000/1 000 logs, 0 erreur, aucun 429 (D33). | Limites de débit du proxy et de la clé sur 48 h. |
| Classement Path of Legends global, saison courante | Population suivie (M1) | Pagination par curseur (`limit`, `after`) jusqu'au rang 1 000. | [J0] Chemin exact de l'endpoint, `limit` maximal par page, champs renvoyés (`rank`, `tag`, `eloRating` ou équivalent). Comportement en début de saison (classement vide ou partiel). |
| `GET /players/{tag}/battlelog` (tag encodé `%23…`) | Combats | Renvoie les derniers combats du joueur, **tous modes confondus** : **30 entrées** observées, jusqu'à 40 (D33). Environ 72 % des entrées sont de type `pathOfLegend`, 12 % de type `unknown` (analyse préliminaire). Les deux côtés d'un même combat ont le même `battleTime` dans 98,3 % des cas et un écart de **1 s** dans 1,6 % des cas (D39). | [J0] Nature des entrées `unknown` (D33). Champs des cartes : `id`, `level`, `maxLevel`, `evolutionLevel`, éventuel marqueur de héros. Champ de la tour (`supportCards`). Le champ `crowns` est-il omis quand il vaut 0 (D21) ? |

Aucun autre endpoint n'est utilisé en J0 ni dans le MVP. L'API n'est jamais appelée par des outils de Claude (D4).

---

## 4. Règles (mécaniques M…)

### 4.1 Population et collecte

| ID | Règle | Pilier(s) | Jalon | Définition précise | Valeurs de départ (clé) |
|----|-------|-----------|-------|--------------------|-------------------------|
| M1 | Population suivie | P1, P3 | J0, MVP | À chaque passage, on lit le classement Path of Legends global de la saison courante, page par page, jusqu'au rang `RANKING_TARGET_SIZE`. **Classement illisible (D27)** : si une page quelconque, la première ou une suivante, n'a pas pu être lue après retries, le classement est illisible et le passage est `failed` (cause `ranking_unreadable`, M21). On ne continue jamais sur un classement partiel. **Tags en double (D27)** : un tag présent plusieurs fois n'est lu qu'une fois (le meilleur rang est retenu) ; `players_targeted` = nombre de **tags distincts** exploitables ; les doublons et les lignes sans tag exploitable sont comptés dans `notes` et ne sont pas des erreurs. Les joueurs visés sont **les joueurs de ce classement, à ce passage**. S'il compte moins de `RANKING_MIN_SIZE` tags distincts (début de saison), le passage est `degraded` et la couverture se calcule sur la taille réelle. | `RANKING_TARGET_SIZE = 1000` ; `RANKING_PAGE_SIZE = 1000` [J0] ; `RANKING_MIN_SIZE = 900` |
| M2 | Segments | P3 | MVP | Segments **emboîtés**, définis par le rang au passage : Top 100 = rangs 1–100, Top 500 = 1–500, Top 1000 = 1–1000. Le segment n'est pas stocké : il se déduit du rang (M10). | `SEGMENT_BOUNDS = [100, 500, 1000]` |
| M3 | Calendrier et déclencheurs | P1, P4 | MVP | **Créneaux** : ceux de `COLLECT_CRON`, toutes les `COLLECT_INTERVAL_H` heures à la minute 17 (00:17, 03:17, …, 21:17 UTC [PROV]). **Déclencheur principal (D38, D40)** : un service externe (cron-job.org, fuseau UTC, mêmes créneaux) appelle `workflow_dispatch` sur `collect.yml` avec le corps `{"ref":"main","inputs":{"trigger":"schedule"}}`. Un tel passage est un **passage planifié** : `trigger = schedule`, `scheduled_at` et `cron_delay_s` calculés (M22), créneau honoré, écart fermé s'il réussit. **Filet de secours** : le cron GitHub de `collect.yml`, laissé à 6 h (`COLLECT_BACKUP_CRON = "17 */6 * * *"`, 4 des 8 créneaux, ligne `cron:` inchangée, D45 (3), D36), donne aussi `trigger = schedule`. Il n'est pas fiable (D38) et n'est jamais le seul déclencheur. Les deux sont coupés si la variable de dépôt `COLLECT_ENABLED` ≠ `true`. **Lancement à la main** (onglet Actions, entrée par défaut) : `trigger = manual`, `scheduled_at` et `cron_delay_s` vides (D34), indépendant de `COLLECT_ENABLED`. **Un seul passage à la fois** (groupe de concurrence `collect`, sans annulation) : si deux déclencheurs tirent sur le même créneau, le second démarre après le premier. **Passage redondant (D45, D48)** : un passage `schedule` dont le créneau (M22) est déjà honoré par un passage antérieur, rejeux exclus, s'arrête à l'**étape 0**, avant tout appel API : aucune ligne `collection_runs`, aucune archive, code de sortie 0 et une annotation `::notice::slot_already_honoured slot=… by_run_id=…` dans le job ; les étapes suivantes (archive, qualité, conservation, fin du job) sont sautées. « Honoré » s'entend au sens de M22 (statut et déclencheur quelconques). Un passage `manual` n'est jamais arrêté ainsi. Toute ligne `cron:` est commitée par l'humain (D36). | `COLLECT_CRON = "17 */3 * * *"` [PROV] ; `COLLECT_INTERVAL_H = 3` [PROV] ; `COLLECT_BACKUP_CRON = "17 */6 * * *"` ; dérivées au §4.7 |
| M4 | Débit et concurrence | P1, P4 | J0, MVP | Les battlelogs sont lus en parallèle, avec un plafond global de requêtes par seconde (seau à jetons) partagé par toutes les tâches. **Pas de rafale (D22)** : le seau a une capacité d'**un seul jeton**, rechargé toutes les `1 / MAX_REQUESTS_PER_SECOND` s (100 ms au départ). Deux départs de requêtes consécutifs sont donc toujours séparés d'au moins cet intervalle, y compris au démarrage et après une pause. La capacité n'est pas une clé de config : elle vaut 1 par définition. Un passage fait environ 1 000 appels de battlelog et 1 à 10 appels de classement. Durée réseau attendue : 1 000 / 10 = 100 s (mesuré : 112 s, D33). | `MAX_CONCURRENCY = 8` ; `MAX_REQUESTS_PER_SECOND = 10` [J0] ; `REQUEST_TIMEOUT_S = 10` |
| M5 | Retries et erreurs | P1 | J0, MVP | **429** : on attend `Retry-After` s'il est fourni, sinon backoff ; tout le débit est mis en pause `RATE_LIMIT_COOLDOWN_S`. **5xx, timeout, erreur réseau** : avant le retry n (n = 1, 2, 3), attente `min(RETRY_BACKOFF_BASE_S × 2^(n−1) × (1 + u), RETRY_BACKOFF_MAX_S)`, avec `u` tiré uniformément dans `[−RETRY_JITTER, +RETRY_JITTER]`. **Le plafond est absolu (D22)** : jitter d'abord, plafond ensuite ; aucune attente ne dépasse `RETRY_BACKOFF_MAX_S`. **404** (tag inconnu ou banni) : pas de retry, compté à part, **jamais compté comme échec**, ni pour M18 ni pour le coupe-circuit (D23, D24). **403** : clé ou IP refusée, le passage s'arrête immédiatement en `failed`. **Coupe-circuit** : il ne juge **que les `ABORT_MIN_CALLS` premières requêtes logiques** du passage (D22). Si au moins `ABORT_ERROR_RATE` d'entre elles (soit ≥ 25 sur 50) échouent après retries, le passage s'arrête en `failed`. Passé ces 50 appels, une dégradation est captée par M18 (`degraded`), pas par un arrêt. | `RETRY_MAX_ATTEMPTS = 4` (1 essai + 3 retries) ; `RETRY_BACKOFF_BASE_S = 2` ; `RETRY_BACKOFF_MAX_S = 30` ; `RETRY_JITTER = 0.2` ; `RATE_LIMIT_COOLDOWN_S = 10` ; `ABORT_ERROR_RATE = 0.5` ; `ABORT_MIN_CALLS = 50` |
| M6 | Plafond par joueur au calcul (Q4) | P1, P3 | MVP (clé seulement), appliqué en v0.2 | La collecte garde **tous** les combats retenus (M7). Le plafond « N combats les plus récents par joueur et par jour » ne s'applique **qu'au calcul** des statistiques, sur le joueur observé, en ordre décroissant de `battle_time`, par jour UTC. Pour le MVP, on mesure seulement la distribution des combats par joueur et par jour (M23). | `PER_PLAYER_DAILY_CAP = 10` ; `PER_PLAYER_DAILY_CAP_ENABLED = true` (lu par `analyze`, ignoré par `collect`) |

### 4.2 Définition d'un combat retenu

| ID | Règle | Pilier(s) | Jalon | Définition précise | Valeurs de départ (clé) |
|----|-------|-----------|-------|--------------------|-------------------------|
| M7 | Combat retenu | P1, P3 | J0, MVP | Une entrée de battlelog est **retenue** si toutes les conditions suivantes sont vraies : (a) `type` ∈ `RETAINED_BATTLE_TYPES` ; (b) `team` et `opponent` sont des listes, avec exactement 1 joueur dans chacune ; (c) chaque joueur a un tag, un champ `crowns` **entier** et exactement 8 cartes, chacune avec un `id` entier, et les deux tags normalisés (M8) sont **différents** ; (d) `battleTime` est lisible. Tests **dans l'ordre (a) → (b) → (c) → (d)** ; une entrée rejetée n'est comptée qu'une fois, au premier test qui échoue. Compteurs dans `collection_runs` : `rejected_other_mode` (échec de (a), répartition par `type` dans `notes`), `rejected_not_1v1` (listes sans exactement 1 joueur chacune ; garde-fou attendu ≈ 0, D18), `rejected_malformed` (échec de (c) ou (d), ou `team` / `opponent` absent ou non liste, D21). On n'invente jamais `crowns = 0` (D21) ; la lecture d'un `crowns` absent comme 0 sera décidée en revue J0 sur mesure (D24). **Type `unknown` (D33)** : ces entrées (≈ 12 % des entrées en préliminaire) tombent en `rejected_other_mode`. J0-3 doit les identifier sur l'archive brute ; si une partie est du Path of Legends, `RETAINED_BATTLE_TYPES` ou la règle (a) est à revoir en revue J0. | `RETAINED_BATTLE_TYPES = ["pathOfLegend"]` [J0] ; `DECK_SIZE = 8` |
| M8 | Normalisation | P1, P2 | J0, MVP | **Tag** : en majuscules, sans espaces, préfixé par `#`. **Temps** : `battleTime` converti en `timestamptz` UTC, tronqué à la seconde. **Orientation canonique** : le joueur `a` est celui dont le tag normalisé est le plus petit (ordre des octets ASCII, tri natif des chaînes Python), `b` l'autre. Toutes les colonnes de tag joueur sont en `text COLLATE "C"` (D19). Toutes les colonnes `_a` / `_b` suivent cette orientation. **Vainqueur** : `1` si `crowns_a > crowns_b`, `2` si `crowns_b > crowns_a`, `0` en cas d'égalité. **Deck** : les 8 `id` triés par ordre croissant ; niveaux et variantes alignés sur cet ordre. | `TAG_PREFIX = "#"` |

### 4.3 Identifiant et déduplication

| ID | Règle | Pilier(s) | Jalon | Définition précise | Valeurs de départ (clé) |
|----|-------|-----------|-------|--------------------|-------------------------|
| M9 | Identifiant de combat | P1 | J0, MVP | **Fonction** `id(t, type, tag_a, tag_b)` = les `BATTLE_ID_BYTES` premiers octets, lus en entier signé big-endian (`bigint`), du SHA-256 de la chaîne UTF-8 `v{BATTLE_ID_VERSION}\|{t}\|{type}\|{tag_a}\|{tag_b}`, avec `tag_a < tag_b` (M8). `t` est écrit `AAAA-MM-JJTHH:MM:SSZ` (`%Y-%m-%dT%H:%M:%SZ`), `type` est la valeur **brute** de l'API, les tags sont normalisés avec `#`, séparateur `\|`, aucun espace. **Exemple** : `v1\|2026-11-10T18:32:45Z\|pathOfLegend\|#20RJ8YQ\|#9CQ2U8LG`. La fonction est inchangée depuis la v1 (`BATTLE_ID_VERSION` reste 1). **Changement v2 (D39)** : `t` n'est plus forcément le `battleTime` de l'observation en cours, c'est l'**heure retenue** du combat (M11). **Invariant** : pour toute ligne de `battles`, `battle_id = id(battle_time, battle_type, tag_a, tag_b)`. Risque de collision sur 10 millions de combats ≈ 3·10⁻⁶ ; les 5 identifiants candidats de M11 ne le changent pas d'ordre de grandeur. | `BATTLE_ID_VERSION = 1` ; `BATTLE_ID_BYTES = 8` |
| M10 | Upsert, fusion et idempotence | P1, P2 | MVP | Une observation rattachée à une ligne existante (M11) ne réécrit **jamais** les données du combat, ni `battle_time` ni `battle_id`. On ne fait que : passer `seen_by_a` / `seen_by_b` à vrai selon le log d'origine, et remplir `rank_a` / `rank_b` s'ils étaient vides. Chaque joueur reçoit le rang qu'il a dans le classement du passage où il est observé pour la première fois (vide s'il est hors classement). Rejouer un passage sur les mêmes réponses produit **0 nouvelle ligne**. Si les observations diffèrent sur les couronnes (non miroir) ou les decks, on garde la première version et on incrémente `merge_conflicts` (attendu : 0). Les conflits **intra-passage** sont comptés aussi en J0 (D29). | — |
| M11 | Déduplication tolérante (D39) | P1 | J0 (mesure), MVP | **Règle.** Deux observations retenues de même **clé de combat** `(type, tag_a, tag_b)` dont les heures normalisées diffèrent d'au plus `DEDUP_TIME_TOLERANCE_S` secondes (\|Δt\| ≤ 2 s, égalité comprise) sont **le même combat**. Les decks n'entrent pas dans la clé : une différence de deck ou de couronnes entre deux observations rapprochées est un `merge_conflicts` (M10), pas un second combat. **Étape 1, regroupement dans le passage** (indépendant de l'ordre de lecture des logs) : on trie les observations du passage par clé puis par heure ; pour chaque clé, la plus ancienne non encore groupée ouvre un groupe, et toute observation dont l'heure dépasse celle de l'ouverture d'au plus 2 s y entre ; la suivante ouvre un nouveau groupe. **Heure retenue d'un groupe** = la plus ancienne de ses observations (ancre). **Étape 2, rattachement à la base, avant toute création** : pour chaque heure distincte `t` du groupe, on calcule les `2 × DEDUP_TIME_TOLERANCE_S + 1` = **5 identifiants candidats** `id(t + k, type, tag_a, tag_b)` pour k = −2…+2, et on les cherche **par clé primaire** (lecture groupée, `get_battles(ids)`). Grâce à l'invariant de M9, cette recherche équivaut exactement à « existe-t-il en base une ligne de même clé avec \|battle_time − t\| ≤ 2 s ? », sans index supplémentaire. Si au moins une ligne est trouvée, le groupe est rattaché à **la plus proche** (plus petit \|Δt\| avec une observation du groupe ; à égalité, la plus petite `battle_time`) : fusion M10, aucune insertion, `battle_id` et `battle_time` inchangés. Si plusieurs lignes distinctes sont trouvées, le cas est compté dans `notes.dedup.ambiguous` (attendu 0 ; toute valeur > 0 est aussi un quasi-doublon M12). Sinon, une ligne est créée avec `battle_time` = ancre et `battle_id = id(ancre, …)`. **Stabilité quand le 2e côté arrive plus tard**, dans le même passage ou dans un autre : il retrouve la ligne par l'étape 2 et s'y fusionne. L'heure retenue est donc la plus ancienne **parmi les observations du passage qui a créé la ligne** ; si le côté le plus ancien n'arrive qu'à un passage ultérieur, la ligne garde son heure (1 s plus tard), car on ne réécrit jamais une clé primaire. Ce cas touche au plus les 1,6 % de combats décalés vus des deux côtés à des passages différents ; il est sans effet sur les statistiques quotidiennes. **Déterminisme** : à réponses égales et passages traités dans l'ordre chronologique (rejeu compris), le résultat est identique quel que soit l'ordre de lecture des logs. **Revanches rapides de la même paire** : deux combats distincts sont séparés au moins par la durée d'un combat et la mise en file (de l'ordre de la minute, toujours bien plus de 2 s) : ils restent distincts. Une marge × 30 au moins sépare la tolérance de cet écart. **Adversaire hors du Top 1000** : vu d'un seul côté (`seen_by_b = false`, `rank_b` vide), ni erreur ni doublon ; s'il entre plus tard dans le Top 1000, la fusion se fait par l'étape 2. **Même joueur sur deux passages** : même heure, donc même identifiant exact, compté en `battles_dup_prev_runs`. **Changement de saison** : aucun effet. **Mesure** : chaque fusion avec Δt ≠ 0 est comptée dans `notes.dedup.time_shift_merges`, avec l'histogramme de \|Δt\| (`notes.dedup.dt_hist`, clés `"1"`, `"2"`). | `DEDUP_TIME_TOLERANCE_S = 2` |
| M12 | Contrôle des quasi-doublons | P1 | MVP | À chaque passage et dans l'agrégat quotidien, on compte les paires de lignes ayant des `battle_id` différents mais la même paire de tags, le même `type`, les mêmes deux decks et un écart \|Δt\| ≤ `QUASI_DUP_WINDOW_S`. Ce compteur `quasi_duplicates` doit valoir **0**. Toute valeur > 0 rend le passage `degraded` et déclenche un écart pour le director. Lecture en v2 : une paire avec \|Δt\| ≤ 2 s est **impossible par construction** (M11) et signale un défaut de la déduplication ; une paire avec 2 s < \|Δt\| ≤ 120 s signale une tolérance trop étroite ou une revanche éclair aux mêmes decks, à examiner. La paire est rattachée au jour de combat de la ligne la plus récente (D26). | `QUASI_DUP_WINDOW_S = 120` |

### 4.4 Deck canonique, rang, archive

| ID | Règle | Pilier(s) | Jalon | Définition précise | Valeurs de départ (clé) |
|----|-------|-----------|-------|--------------------|-------------------------|
| M13 | Hash de deck canonique | P2, P3 | MVP (stocké), exploité en v0.3 | `deck_hash` = les `DECK_HASH_BYTES` premiers octets, lus en entier signé big-endian (`bigint`), du SHA-256 de la chaîne UTF-8 `{id1}-{id2}-…-{id8}`, ids triés par ordre croissant, en décimal sans zéro initial, séparés par `-`. Exemple : `26000000-26000001-26000010-26000014-26000021-26000030-28000000-28000008`. Par défaut, les variantes **n'entrent pas** dans le hash. | `DECK_HASH_BYTES = 8` ; `DECK_HASH_INCLUDES_VARIANTS = false` |
| M14 | Niveaux et variantes | P2 | MVP | **Niveaux** : niveau normalisé sur l'échelle maximale [J0 : `level` brut ou `level + (MAX_CARD_LEVEL − maxLevel)`], 5 bits par carte dans l'ordre trié, dans un `bigint` (40 bits utiles). **Variantes** : 2 bits par carte (0 = normale, 1 = évolution, 2 = héros, 3 = réservé), dans un `int4`. Information absente → colonne vide (pas de 0 inventé). | `MAX_CARD_LEVEL = 16` [J0] ; `LEVEL_BITS = 5` ; `VARIANT_BITS = 2` |
| M15 | Rang au moment de la collecte | P3 | MVP | Le rang de chaque passage est historisé dans `player_rankings`. Dans `battles`, `rank_a` / `rank_b` reprennent le rang du passage où le joueur est observé pour la première fois (M10). Le rang **au moment du combat** est inconnu : on utilise celui du passage, avec un écart d'au plus `COLLECT_INTERVAL_H` heures (3 h [PROV]) plus le retard du créneau. Ce choix est documenté dans le snapshot. | — |
| M16 | Archive brute hors base (D6) | P1, P2, P4 | J0 (mesure), MVP | **Contenu, un fichier `jsonl.gz` par passage** : (1) un enregistrement `meta` : `run_id`, `started_at`, `git_sha`, `config_hash`, `trigger`, `gh_run_id`, `gh_run_attempt`, `fatal`, **`http`** (valeurs de `requests_total`, `http_attempts`, `http_429`, `http_5xx`, `http_timeout`, `retries_total` et `requests_failed`) et **`merge_conflicts_intra_run`** (D35, D42) ; (2) les pages brutes du classement ; (3) le JSON brut de **chaque observation d'un combat nouveau** (créé par ce passage) : si les deux côtés d'un combat nouveau ont été vus dans le passage avec un contenu différent (heure décalée de M11, couronnes ou decks), les deux JSON sont archivés, sinon un seul ; (4) un **manifeste par joueur** (D34) : `tag`, `rank`, statut de l'appel, nombre d'entrées, `rejected` (compteurs par cause et `type` des entrées ignorées), `times_n`, `t_old`, `t_new` (assez pour rejouer M20) et les `battle_id` **rattachés** (après M11) de ses entrées retenues. **Rejeu** (`--replay`, local) : les archives sont traitées dans l'ordre chronologique ; chaque archive donne une ligne `trigger = manual` portant `notes.replay_of` (identifiants du passage d'origine) ; les colonnes `*_run_id` pointent vers les `run_id` du rejeu (D35). Une archive antérieure à D35, sans `meta.http` ou `meta.merge_conflicts_intra_run`, reste lisible : les champs absents sont listés dans `notes.replay_meta_missing` et les compteurs correspondants ne sont pas des mesures. **Ce que l'archive reconstruit** : `battles`, `player_rankings`, `players` et les compteurs de `collection_runs`, **sauf** (D42) les conflits de fusion avec des passages antérieurs (`merge_conflicts` hors intra-passage), car le JSON d'un combat déjà en base n'est pas réarchivé. **Destination** : release mensuelle `archive-AAAA-MM` (mois UTC de `started_at`, D9) ; `archive_ref` et `archive_bytes` dans `collection_runs`. **Exception J0 (D17)** : logs complets dans la release `j0-probe`. | `ARCHIVE_FORMAT = "jsonl.gz"` ; `ARCHIVE_DAILY_WARN_MB = 10` |

### 4.5 Métriques de qualité (calculées à chaque passage, stockées dans `collection_runs`)

| ID | Métrique | Pilier(s) | Jalon | Formule | Seuils (clé) |
|----|----------|-----------|-------|---------|--------------|
| M17 | Couverture des joueurs | P1 | J0, MVP | `coverage = players_ok / players_targeted`, où `players_targeted` = nombre de tags distincts du classement lu (≤ 1 000, M1) et `players_ok` = battlelogs reçus en 2xx. Les 404 restent au dénominateur et sont listés à part (`players_404`). `degraded` si `coverage < COVERAGE_MIN`. | `COVERAGE_MIN = 0.90` (sinon `degraded`) ; `COVERAGE_TARGET = 0.98` (avertissement seulement) |
| M18 | Taux d'erreurs API | P1 | J0, MVP | `api_error_rate = requêtes logiques en échec après retries / requêtes logiques`. Les 404 comptent au dénominateur, jamais au numérateur (D23). Un échec = 5xx, timeout ou erreur réseau encore présent après `RETRY_MAX_ATTEMPTS` tentatives, ou 429 non résolu. Taux bruts par catégorie : `http_429_rate = réponses 429 / tentatives HTTP`, de même pour 5xx et timeouts, et `retries_total`. `degraded` si `api_error_rate > API_ERROR_RATE_MAX`. | `API_ERROR_RATE_WARN = 0.02` (avertissement) ; `API_ERROR_RATE_MAX = 0.10` (sinon `degraded`) ; `HTTP_429_RATE_WARN = 0.01` (avertissement) |
| M19 | Nouveaux combats et doublons | P1 | J0, MVP | Sur les observations retenues du passage, après M11 : `battles_new` (lignes créées), `battles_dup_intra_run` (observations rattachées à un groupe déjà ouvert dans le même passage, **y compris à Δt ≠ 0**), `battles_dup_prev_runs` (observations rattachées à une ligne déjà en base, y compris à Δt ≠ 0). `cross_seen` (D34) = nombre de combats du passage vus des deux côtés **dans ce passage**, fusions tolérantes comprises. `dup_rate = (intra + prev) / retained_seen` ; `cross_seen_rate = cross_seen / battles_new`. Un `dup_rate` élevé est **normal**. Effet de D39 : par rapport à la v1.2, ≈ 1,6 % des combats vus des deux côtés passent de « deux lignes » à « une ligne et un doublon » ; `battles_new` baisse d'autant, `cross_seen` monte d'autant. `notes.dedup` (M11) porte `time_shift_merges`, `dt_hist` et `ambiguous`. Les observations ignorées par M27 (trop anciennes) sont dans `retained_seen` et dans `notes.retention_skipped`, ni nouvelles ni doublons. | Pas de seuil bloquant ; suivi de la tendance |
| M20 | Trous probables et combats manqués estimés | P1 | J0, MVP | Pour chaque joueur lu avec succès, soit `L` = `last_battle_time_seen` (dernier combat de tout mode vu lors d'une lecture précédente réussie), `n` = nombre d'entrées du log, `t_old` / `t_new` = entrées la plus ancienne et la plus récente. **Log plein** : `n ≥ BATTLELOG_CAPACITY` (30, D33). **Recouvrement** : au moins une entrée a `battle_time ≤ L`. **Trou probable** : log plein, sans recouvrement, et `L` connu. Combats manqués estimés : `max(0, (t_old − L) × (n − 1) / (t_new − t_old)) × part_pol`, `part_pol` = part d'entrées retenues dans son log. `missed_battles_est` = somme. **Cas `t_new = t_old` (D23)** : compté en trou, estimation 0. Si `battles_new + missed_battles_est = 0`, le taux vaut 0. **`players_new` (D34)** = tags classés au passage et absents de la table `players` ; un joueur sans `L` connu n'est **jamais** compté en trou. `degraded` si `players_gap_probable / joueurs lus > GAP_PLAYER_RATE_MAX` ou si le taux de manqués `> MISSED_BATTLE_RATE_MAX`. | `BATTLELOG_CAPACITY = 30` [J0] ; `GAP_PLAYER_RATE_MAX = 0.05` ; `MISSED_BATTLE_RATE_MAX = 0.03` (`missed_est / (battles_new + missed_est)`) |
| M21 | Statut du passage et signalement | P1, P4 | MVP | `running` à l'ouverture (ligne écrite **avant** les appels). En fin de passage, statut calculé à partir des métriques **et** d'une éventuelle cause fatale (D23). **Causes `fatal`** (`notes.fatal`), qui donnent `failed` quelles que soient les métriques : `ranking_unreadable` (classement illisible ou partiel, M1, D27) ; `forbidden` (403, M5) ; `circuit_open` (coupe-circuit, M5) ; `run_timeout` (échéance de `RUN_TIMEOUT_MIN` atteinte) ; `missing_token` (`CR_API_TOKEN` absent ou vide, aucun appel, D29) ; `internal_error` (exception inattendue, D29). **Échéance (D27)** : la lecture reçoit une échéance à `RUN_TIMEOUT_MIN` du début ; à l'échéance, aucune nouvelle requête ne part, les réponses déjà reçues sont traitées, archivées et comptées, et le passage est `failed` (`run_timeout`). **Timeout du job (D29)** : `timeout-minutes` des jobs de sonde et de collecte = 40 > `RUN_TIMEOUT_MIN`, pour que le script s'arrête de lui-même et laisse sa trace ; il doit aussi rester < `COLLECT_INTERVAL_H × 60` (180 min). **Cause `failed` issue d'une métrique** : `db_size_pct ≥ DB_SIZE_FAIL_RATIO` (M25). Sinon `degraded` si une borne du §4.6 est franchie. Sinon `ok`. Une ligne restée `running` au passage suivant devient `abandoned`. **Signalement** : `failed` → code de sortie non nul, workflow en échec, notification GitHub. `degraded` → `::warning::` et ligne dans l'agrégat quotidien. Aucun trou n'est silencieux. | `RUN_TIMEOUT_MIN = 30` ; `timeout-minutes: 40` (YAML, vérifié par `tests/test_config.py`) |
| M22 | Retard, créneaux manqués, trous de calendrier | P1, P4 | J0, MVP | **Passages pris en compte** : toutes les lignes sauf les rejeux (`notes.replay_of`, D35). **Retard** : pour un passage `schedule`, `scheduled_at` = dernier créneau de `COLLECT_CRON` ≤ `started_at`, `cron_delay_s = started_at − scheduled_at` ; pour un passage `manual`, les deux sont vides (D34). **Créneau honoré (D26, D32)** : un créneau est honoré par un passage démarré dans `[créneau, créneau + COLLECT_SLOT_TOLERANCE_MIN]`, quels que soient son statut (`failed` compris) et son déclencheur (`manual` compris). **Un passage n'honore qu'un seul créneau** : le sien (le dernier créneau ≤ `started_at`) s'il est libre, sinon le plus ancien créneau antérieur encore libre dont la fenêtre le contient. Un **créneau manqué** est un créneau non honoré une fois sa fenêtre close ; une fenêtre pas encore close à `now` n'est pas comptée. **Trou de calendrier** : écart de plus de `COLLECT_MAX_GAP_H` entre deux passages **`ok` ou `degraded` de déclencheur `schedule`** consécutifs ; un passage `failed` ou manuel **ne ferme pas** un écart (D26). Après le dernier passage réussi, l'écart court jusqu'à `now` (écart ouvert compté, D26) ; avant le tout premier passage réussi du service, aucun écart n'est compté. Un écart est compté pour chaque jour UTC qu'il recouvre. **Par passage (D34)** : le passage calcule ces indicateurs pour lui-même dans `notes.calendar`, en **avertissement seulement** ; la référence est `quality_daily`. | `CRON_DELAY_WARN_MIN`, `COLLECT_SLOT_TOLERANCE_MIN`, `COLLECT_MAX_GAP_H` : §4.7 |
| M23 | Durée, minutes Actions, distribution par joueur | P4, P1 | J0, MVP | `duration_s = finished_at − started_at` (temps du script). **Durée du job (D20)** = `job_finished_at − job_started_at` (`job_finished_at` écrit par la dernière étape `if: always()`). Minutes d'un job = durée arrondie à la minute supérieure. Minutes projetées sur un mois = Σ des minutes de job sur `ROLLING_DAYS` jours glissants × `DAYS_PER_MONTH` / `ROLLING_DAYS`. Une ligne sans `job_finished_at` n'est pas estimée ; leur nombre est reporté. Les **rejeux**, exécutés en local, ne consomment aucune minute et sont exclus (D42). Distribution des combats retenus par joueur et par jour UTC (p50, p90, p99, max), en entrée de M6. | `RUN_DURATION_WARN_MIN = 15` ; `ACTIONS_MINUTES_MONTHLY_BUDGET = 2000` ; `ACTIONS_MINUTES_WARN_RATIO = 0.75` ; `ROLLING_DAYS = 7` ; `DAYS_PER_MONTH = 30` |
| M24 | Rotation du classement | P1, P3 | J0, MVP | `players_entered` / `players_left` = tags présents dans le classement de ce passage et absents du précédent, ou l'inverse. Les combats joués par un sortant depuis sa dernière lecture sont perdus : limite d'échantillonnage, pas un trou (D13). | Pas de seuil |
| M25 | Taille de la base et quota | P4 | J0, MVP | **Deux mesures (D34)** : `pg_database_size(current_database())` **avant** l'écriture (garde : si `≥ DB_SIZE_FAIL_RATIO × DB_QUOTA_BYTES`, le passage est `failed` sans rien écrire dans `battles`) et **après** l'upsert (valeur enregistrée dans `db_size_bytes`, `db_size_pct = db_size_bytes / DB_QUOTA_BYTES`). Croissance quotidienne moyenne sur `ROLLING_DAYS` jours. `days_to_warn = (DB_SIZE_WARN_RATIO × quota − taille) / croissance` ; **vide si la croissance est ≤ 0** (régime stable atteint grâce à M27, pas d'échéance). Si `db_size_pct ≥ DB_SIZE_WARN_RATIO`, chaque passage est `degraded` jusqu'à décision de l'humain. | `DB_QUOTA_BYTES = 500 000 000` ; `DB_SIZE_WARN_RATIO = 0.70` ; `DB_SIZE_FAIL_RATIO = 0.90` ; `DB_DAYS_TO_WARN_MIN = 30` (avertissement) |
| M26 | Agrégat de qualité quotidien | P1 | MVP | Par jour UTC, **rejeux exclus** (D35) : passages attendus (`24 / COLLECT_INTERVAL_H`) ; passages `ok`, `degraded`, `failed`, `abandoned` ; créneaux manqués et trous de calendrier (M22) ; couverture min et moyenne **sur les seuls passages `ok` et `degraded`** (D26) ; taux de joueurs en trou ; `missed_battles_est` et taux de manqués ; combats nouveaux par jour de combat et par jour de collecte ; `quasi_duplicates` (rattachés au jour de combat de la ligne la plus récente, D26) ; `merge_conflicts` ; taille de la base et `days_to_warn` ; minutes Actions projetées. Le jour est **valide** si : `runs_ok ≥ COLLECT_RUNS_PER_DAY_MIN`, `calendar_gaps = 0`, au moins un passage `ok`/`degraded` et couverture ≥ `COVERAGE_MIN` pour chacun, taux de trous ≤ `GAP_PLAYER_RATE_MAX`, taux de manqués ≤ `MISSED_BATTLE_RATE_MAX`, `quasi_duplicates = 0`. Une ligne par jour dans **`quality_daily`**, avec `is_valid` et `reasons`. Un jour antérieur à la coupure de conservation (M27) n'est **plus recalculé** : sa ligne est figée. | Clés ci-dessus et §4.7 ; produit par `python -m tracker.quality` |
| M27 | Conservation en base et purge par saison (D31, D46, D47) | P1, P4 | MVP | **Saison (D47)** : une saison Clash Royale commence le **premier lundi de chaque mois à 08:00 UTC** (`SEASON_START_WEEKDAY = 0`, `SEASON_RESET_HOUR_UTC = 8`, reset indiqué par l'humain, D49) et finit au début de la suivante ; elle dure donc 28 ou 35 jours (`SEASON_MAX_DAYS = 35`). Un combat du premier lundi **avant 08:00 UTC appartient à la saison précédente**. `debut(s)` se calcule par le calendrier, sans appel API (`config.season_start`, `config.season_of`). Exemples : 2026-11-02 08:00 → 2026-12-07 08:00 (35 j) → 2027-01-04 08:00 (28 j) → 2027-02-01 08:00 (le 1er est un lundi, 28 j). **Coupure** `C = season_purge_cutoff(now)` : soit `s` la saison qui contient l'instant `now`. Si `now ≥ debut(s) + SEASON_PURGE_GRACE_DAYS` jours (le lundi qui suit le reset, à 08:00 UTC), `C = debut(s)` ; sinon `C = debut(s − 1)` (la saison précédente est dans son délai de grâce). Le test porte sur l'**instant**, donc le délai de grâce vaut exactement 7 jours. `C` ne prend que des valeurs de début de saison et ne change qu'une fois par saison : **on purge toujours des saisons entières**, jamais une partie. **Quand purger** : étape de purge après `tracker.quality`, exécutée (1) au **premier passage après 00:00 UTC** qui atteint l'étape (00:17 en régime normal ; rattrape un passage manqué, coûte une requête indexée) et (2) au **premier passage qui suit un changement de coupure** (09:17 le lundi où la saison en cours atteint 7 jours). Elle s'arrête sans rien faire si un passage du jour porte déjà `notes.retention.cutoff` égal à la coupure courante ; elle est idempotente (la rejouer à coupure égale ne supprime rien) et laisse sa trace dans `notes.retention` (§5.1). Elle supprime les lignes de `battles` dont `battle_time < C` et les lignes de `player_rankings` des passages dont `started_at < C` (même coupure, D45 (4)). Exemple : le 2026-12-14, le passage de 00:17 a `C` = 2026-11-02T08:00Z et ne purge rien de novembre ; la coupure passe à 2026-12-07T08:00Z à 08:00 et le passage de 09:17 purge toute la saison de novembre. **Contenu en base** : la saison en cours et, pendant ses 7 premiers jours, toute la saison précédente. Fenêtre conservée : de 7 jours (juste après une purge) à au plus 35 + 7 = **42 jours plus au plus un intervalle de collecte** (le temps entre le changement de coupure et le passage qui purge, ≈ 1 h 17 en régime normal, ≤ `COLLECT_INTERVAL_H` + retard) ; 28 + 7 = 35 j au plus pour une saison de 28 j. `RETENTION_DAYS = SEASON_MAX_DAYS + SEASON_PURGE_GRACE_DAYS = 42` n'est **qu'une borne de dimensionnement** (§5.2) : aucune règle ne purge sur `RETENTION_DAYS`. **Délai de grâce** : réservé à l'archivage de fin de saison (v0.2.1, §9.4) ; au MVP rien n'est archivé et M16 suffit. Pendant le délai, les combats tardifs de la saison précédente (logs de joueurs peu actifs) sont encore acceptés. **Garde P1** : une ligne de `battles` dont le passage créateur (`first_run_id`) n'a pas d'`archive_ref` n'est pas supprimée ; leur nombre est signalé en `::warning::` et dans les notes, et leur suppression attend une décision de l'humain ; c'est la seule exception à la purge par saison entière. **Garde saison** (s'appliquera avec v0.2.1, absente du MVP) : une saison non archivée n'est jamais purgée (§9.4). **Conservés sans limite** : `collection_runs`, `quality_daily` (agrégats quotidiens) et `players` (nécessaire à `L`, M20). **Collecte** : une observation retenue dont l'heure est `< C` n'est ni insérée ni fusionnée (sinon un combat purgé reviendrait comme nouveau depuis le log d'un joueur inactif) ; elle est comptée dans `notes.retention_skipped`. **Effet** : la quantité de lignes suit une dent de scie (7 → 35 ou 42 jours) ; l'espace libéré est réutilisé par l'autovacuum, sans `VACUUM FULL`, donc `pg_database_size` reste proche du **pic** après le premier cycle complet : le quota se dimensionne au pic de 42 j (§5.2). L'historique complet reste reconstructible depuis les archives M16 (D9). **Démarrage** : si le service démarre en cours de saison, la première purge de saison a lieu 7 jours après le début de la saison suivante et ne supprime que la saison partielle. **Rejeu** : un rejeu local ne purge pas ; il applique la coupure de son `now`. **Heure du reset** : 08:00 UTC (D49) ; un contrôle par observation (classement vidé ou partiel, M1, et changement de `season_id` [J0]) au reset du 2026-12-07 le confirme (Q12). | `SEASON_START_WEEKDAY = 0` ; `SEASON_RESET_HOUR_UTC = 8` (D49) ; `SEASON_MAX_DAYS = 35` ; `SEASON_PURGE_GRACE_DAYS = 7` [PROV] ; borne dérivée `RETENTION_DAYS = SEASON_MAX_DAYS + SEASON_PURGE_GRACE_DAYS = 42` (dimensionnement seulement, vérifiée par `tests/test_config.py`) ; `RETENTION_TARGET_RATIO = 0.60` |

### 4.6 Bornes des seuils et effet sur le statut (D23)

Toutes les comparaisons sont faites sur les valeurs exactes, sans arrondi. Les bornes ci-dessous sont **les seules** qui changent le statut d'un passage (M21).

| Règle | Condition | Effet |
|---|---|---|
| M1 | `ranking_size < RANKING_MIN_SIZE` (tags distincts) | `degraded` |
| M12 | `quasi_duplicates > 0` | `degraded` |
| M17 | `coverage < COVERAGE_MIN` | `degraded` |
| M18 | `api_error_rate > API_ERROR_RATE_MAX` (404 exclus des échecs) | `degraded` |
| M20 | `players_gap_probable / joueurs lus > GAP_PLAYER_RATE_MAX` | `degraded` |
| M20 | `missed_battles_est / (battles_new + missed_battles_est) > MISSED_BATTLE_RATE_MAX` | `degraded` |
| M25 | `db_size_pct ≥ DB_SIZE_WARN_RATIO` | `degraded` |
| M25 | taille avant écriture `≥ DB_SIZE_FAIL_RATIO × DB_QUOTA_BYTES` | `failed`, avant l'écriture |
| M21 | cause `fatal` : `ranking_unreadable`, `forbidden`, `circuit_open`, `run_timeout`, `missing_token`, `internal_error` | `failed` |

**Seuils « avertissement seulement »** : annotation `::warning::` et mention dans `notes` ou dans l'agrégat quotidien, **sans changer** le statut ni la validité du jour.

| Clé | Règle | Condition d'avertissement |
|---|---|---|
| `COVERAGE_TARGET` | M17 | `coverage < COVERAGE_TARGET` |
| `API_ERROR_RATE_WARN` | M18 | `api_error_rate > API_ERROR_RATE_WARN` |
| `HTTP_429_RATE_WARN` | M18 | `http_429_rate > HTTP_429_RATE_WARN` |
| `CRON_DELAY_WARN_MIN` | M22 | `cron_delay_s > CRON_DELAY_WARN_MIN × 60` |
| — | M22 | créneau manqué ou écart détecté par le passage lui-même (`notes.calendar`, D34) |
| `RUN_DURATION_WARN_MIN` | M23 | `duration_s > RUN_DURATION_WARN_MIN × 60` |
| `ACTIONS_MINUTES_WARN_RATIO` | M23 | minutes projetées `> ACTIONS_MINUTES_WARN_RATIO × ACTIONS_MINUTES_MONTHLY_BUDGET` |
| `DB_DAYS_TO_WARN_MIN` | M25 | `days_to_warn < DB_DAYS_TO_WARN_MIN` |
| `ARCHIVE_DAILY_WARN_MB` | M16 | archive du jour `> ARCHIVE_DAILY_WARN_MB` Mo |
| — | M11 | `notes.dedup.ambiguous > 0` |
| — | M27 | lignes non purgées faute d'archive |

### 4.7 Valeurs dérivées de la cadence [PROV] (D11, D44)

Les seuils « sans trou » de D11 ont été écrits pour 6 h (≥ 4 passages `ok`, écart ≤ 8 h). Ils sont réexprimés en **formules de `COLLECT_INTERVAL_H` = I**, pour qu'un changement de cadence en revue J0 les déplace tous ensemble. `tests/test_config.py` vérifie les formules.

| Clé | Formule | Valeur à 6 h (v1.2) | **Valeur v2 à I = 3 h** | Sens |
|---|---|---|---|---|
| `COLLECT_CRON` | `"17 */I * * *"` | `17 */6 * * *` | **`17 */3 * * *`** | 8 créneaux/jour, à la minute 17 |
| passages attendus | `24 / I` | 4 | **8** | M26 `runs_expected` |
| `COLLECT_SLOTS_MISSED_TOLERATED` | constante (D45) | 0 | **1** | M26 : créneaux manqués tolérés par jour |
| `COLLECT_RUNS_PER_DAY_MIN` | `24 / I − COLLECT_SLOTS_MISSED_TOLERATED` | 4 | **7** | M26 : au moins 7 passages `ok` sur 8 |
| `COLLECT_SLOT_TOLERANCE_MIN` | `I × 60 / 3` | 120 | **60** | M22 |
| `COLLECT_MAX_GAP_H` | `(1 + COLLECT_SLOTS_MISSED_TOLERATED) × I + COLLECT_SLOT_TOLERANCE_MIN / 60` | 8 | **7** | M22 : un créneau manqué isolé ouvre un écart de ≈ 2I = 6 h (+ retard ≤ 1 h) ≤ 7 h, toléré ; deux créneaux consécutifs manqués (≈ 9 h) invalident le jour. Avec 0 toléré, la formule redonne `I + 1` = 4 h |
| `CRON_DELAY_WARN_MIN` | `COLLECT_SLOT_TOLERANCE_MIN / 2` | 60 | **30** | avertissement M22 |
| écart max du rang (M15) | `I` h + retard | 6 h | **3 h** | M15 |
| minutes Actions/mois | `(24 / I) × DAYS_PER_MONTH × ⌈job⌉` | 4 × 30 × 3 = 360 | **8 × 30 × 3 = 720** | M23 ; ⌈job⌉ = 3 min (job p95 = 131 s, arrondi GitHub à la minute supérieure par job) ; sous 1 500 (75 % de 2 000) avec ≈ 780 min de marge pour la CI, les relances et le cron de secours |
| assets d'archive/mois | `(24 / I) × 31` | 124 | **248** | < 1 000 par release (D9) |
| lignes `player_rankings`/jour | `(24 / I) × 1 000` | 4 000 | **8 000** (≈ 0,64 Mo/jour) | §5.2 |

Pire cas des minutes : le cron de secours reste à 6 h (`COLLECT_BACKUP_CRON`, D45 (3)) et ne tire que sur 4 des 8 créneaux. S'il tirait à chacun d'eux en plus de cron-job.org, le second job s'arrête à l'étape 0 (M3, D48) et coûte ≈ 1 min arrondie, soit ≈ 720 + 4 × 30 × 1 = 840 min/mois, sous 1 500. D38 observe un cron GitHub qui tire rarement (1 fois sur 9) ; l'avertissement M23 couvre ce risque.

**Jour valide (D45 (1))** : à I = 3 h, un jour est valide avec au moins 7 passages `ok` sur 8 et aucun écart de plus de 7 h entre deux passages planifiés réussis. Un seul retard ou un seul créneau manqué de cron-job.org n'invalide pas le jour ; deux créneaux consécutifs manqués, ou deux créneaux manqués dans le jour, l'invalident. Si la revue J0 change I, les deux seuils suivent la formule (par exemple I = 2 h : 11 sur 12, écart max 4 h 40).

---

## 5. Modèle de données logique (D6)

Le schéma physique (types exacts, index, RLS) revient au game-architect. Ce modèle fixe le **contenu**. Il est aligné sur la migration `supabase/migrations/20261112000000_mvp_schema.sql`. La v2 n'ajoute **aucune colonne** : les nouveaux compteurs vont dans `collection_runs.notes`.

### 5.1 Tables

**`battles`**, une ligne par combat retenu et dédupliqué (M11), conservée jusqu'à la purge de sa saison (M27) :

| Colonne | Type (migration) | Règle |
|---|---|---|
| `battle_id` | `bigint`, clé primaire ; invariant `battle_id = id(battle_time, battle_type, tag_a, tag_b)` | M9, M11 |
| `battle_time` | `timestamptz`, non nul, indexé : **heure retenue** (ancre M11) | M8, M11 |
| `battle_type` | `text`, non nul : valeur **brute** du champ `type` (D14) | M7, M9 |
| `tag_a`, `tag_b` | `text COLLATE "C"`, non nul ; contrainte `tag_a < tag_b` (D19) | M8 |
| `crowns_a`, `crowns_b` | `smallint`, non nul | |
| `winner` | `smallint`, non nul : 0 = égalité, 1 = a, 2 = b ; cohérent avec les couronnes | M8 |
| `deck_a`, `deck_b` | `integer[]`, non nul, `cardinality = 8`, triés | M8 |
| `deck_hash_a`, `deck_hash_b` | `bigint`, non nul | M13 |
| `levels_a`, `levels_b` | `bigint` (5 bits × 8), vide si inconnu | M14 |
| `variants_a`, `variants_b` | `integer` (2 bits × 8), vide si inconnu | M14 |
| `tower_a`, `tower_b` | `integer`, vide si absent [J0] | |
| `rank_a`, `rank_b` | `smallint`, vide si hors classement | M10, M15 |
| `seen_by_a`, `seen_by_b` | `boolean`, non nul, défaut `false` | M10 |
| `first_run_id` | `integer`, non nul → `collection_runs` | M27 (garde) |

Index : la clé primaire et un index sur `battle_time`. La recherche de M11 passe par la clé primaire ; M12 et M27 restreignent par `battle_time`. Pas d'index sur `(tag_a, tag_b)`.

**`players`** (table technique, aucune donnée de profil) : `tag` (`text COLLATE "C"`, clé primaire), `last_battle_time_seen` (M20, tout mode), `last_fetch_run_id`, `first_seen_run_id`. **Pas de nom**, ni de clan, ni de trophées. Non purgée.

**`player_rankings`** : `run_id`, `rank` (`smallint`), `tag` (`text COLLATE "C"`), `rating` (`integer` [J0]) ; clé primaire `(run_id, rank)`. Purgée avec la même coupure que `battles` (M27).

**`collection_runs`**, une ligne par passage, non purgée : colonnes de la v1.2 inchangées (`run_id`, `trigger`, `scheduled_at`, `started_at`, `finished_at`, `status`, `git_sha`, `config_hash`, `season_id` [J0], `ranking_size`, `players_targeted`, `players_ok`, `players_404`, `players_error`, `players_new`, `players_entered`, `players_left`, `players_log_full`, `players_gap_probable`, `requests_total`, `http_attempts`, `http_429`, `http_5xx`, `http_timeout`, `retries_total`, `entries_seen`, `rejected_other_mode`, `rejected_not_1v1`, `rejected_malformed`, `retained_seen`, `battles_new`, `battles_dup_intra_run`, `battles_dup_prev_runs`, `cross_seen`, `merge_conflicts`, `quasi_duplicates`, `missed_battles_est`, `cron_delay_s`, `duration_s`, `db_size_bytes`, `db_size_pct`, `archive_ref`, `archive_bytes`, `gh_run_id`, `gh_run_attempt`, `job_started_at`, `job_finished_at`) et `notes` (`jsonb`). Précisions v2 : `trigger = schedule` pour cron-job.org et le cron de secours, `manual` pour un lancement à la main et pour un rejeu ; `scheduled_at` et `cron_delay_s` vides si `manual` (D34).

**Clés de `notes` fixées par la spec** (les autres sont libres) :

| Clé | Contenu | Règle |
|---|---|---|
| `fatal`, `fatal_detail` | cause fatale et texte filtré, sans jeton | M21 |
| `calendar` | indicateurs M22 calculés par le passage (avertissement) | M22, D34 |
| `dedup` | `time_shift_merges`, `dt_hist`, `ambiguous` | M11 |
| `retention_skipped` | observations ignorées car antérieures à la coupure | M27 |
| `retention` | trace de la purge, écrite sur la ligne du passage qui l'exécute (premier passage après 00:00 UTC qui atteint l'étape, et premier passage qui suit un changement de coupure, M27) : `{"cutoff", "battles_deleted", "rankings_deleted", "kept_no_archive"}` (coupure `C` en ISO 8601 UTC, lignes supprimées dans `battles` et `player_rankings`, lignes gardées faute d'`archive_ref`). Un passage qui trouve déjà, dans les passages du jour, `notes.retention.cutoff` égal à la coupure courante n'écrit rien ; une purge rejouée à coupure égale enregistre 0 suppression | M27, D47, D48 |
| `replay_of`, `replay_meta_missing` | identifiants du passage d'origine ; champs `meta` absents de l'archive rejouée | M16, D35, D42 |
| `deferred_to_analyze` | (J0 seulement) colonnes inter-passages laissées à `null` | §8, D29 |
| répartition des `type` ignorés, tags en double et lignes sans tag du classement, distribution M23 | comptages | M1, M7, M23 |

**`quality_daily`** (M26), une ligne par jour UTC, non purgée : colonnes de la v1.2 inchangées (`day`, `runs_expected`, `runs_ok`, `runs_degraded`, `runs_failed`, `runs_abandoned`, `slots_missed`, `calendar_gaps`, `coverage_min`, `coverage_avg`, `gap_player_rate`, `missed_battles_est`, `missed_battle_rate`, `battles_by_battle_day`, `battles_by_collect_day`, `quasi_duplicates`, `merge_conflicts`, `db_size_bytes`, `days_to_warn`, `actions_minutes_projected`, `is_valid`, `reasons`, `computed_at`).

**Accès** : RLS activée sur les 5 tables. Le futur rôle de lecture (v0.4) lit `battles`, `player_rankings`, `collection_runs` et `quality_daily` ; `players` reste fermée. Écritures par le seul secret `SUPABASE_DB_URL` (D16).

### 5.2 Taille de la base avec conservation (M25, M27)

Mesures disponibles : ≈ **343 o par combat** (`battles`, index compris, mesure locale de l'architecte, D14) ; ≈ **14 700 combats uniques par jour** et ≈ **5,4 Mo/jour** à 6 h (analyse préliminaire J0, échantillon trop petit pour trancher) ; `player_rankings` ≈ 80 o par ligne (estimation).

**Formules.**
- `S_jour` = combats uniques/jour × 343 o + `(24 / I) × 1 000 × 80` o + ≈ 0,05 Mo (autres tables).
- `S_fixe` = schémas système de Supabase + `collection_runs`, `quality_daily`, `players` [J0].
- **Taille au pic** (juste avant la purge d'une saison de 35 j, M27) : `S_pic = S_fixe + RETENTION_DAYS × S_jour`, avec `RETENTION_DAYS = SEASON_MAX_DAYS + SEASON_PURGE_GRACE_DAYS = 42` (borne de dimensionnement). L'intervalle de collecte au plus qui s'ajoute (≈ 1 h 17 en régime normal) pèse < 1 Mo et est négligé. Le creux après purge (`S_fixe + 7 × S_jour`) ne rend pas d'espace au quota : `pg_database_size` reste proche du pic après le premier cycle (autovacuum sans `VACUUM FULL`). **On dimensionne au pic.**
- **Conservation maximale** `R_max = ⌊(RETENTION_TARGET_RATIO × DB_QUOTA_BYTES − S_fixe) / S_jour⌋`, avec `RETENTION_TARGET_RATIO = 0.60` (10 points de marge sous `DB_SIZE_WARN_RATIO`) ; condition : `R_max ≥ 42`. `R_70` = même formule avec `DB_SIZE_WARN_RATIO = 0.70`.

| Scénario à 3 h | Combats/jour | `S_jour` | Pic à 42 j (`S_fixe` ≈ 20 Mo) | Pic d'une saison de 28 j (35 j en base) | `R_max` (60 %) | `R_70` |
|---|---|---|---|---|---|---|
| Préliminaire | 14 700 | ≈ 5,73 Mo | **≈ 261 Mo (52 %)** | ≈ 221 Mo (44 %) | 48 j | 57 j |
| Haut (cadence 3 h qui récupère une partie des combats manqués à 6 h) | 20 000 | ≈ 7,55 Mo | **≈ 337 Mo (67 %)** | ≈ 284 Mo (57 %) | 37 j | 43 j |
| Bas | 10 000 | ≈ 4,12 Mo | **≈ 193 Mo (39 %)** | ≈ 164 Mo (33 %) | 67 j | 80 j |

Détail du préliminaire : `S_jour` = 14 700 × 343 o (5,04 Mo) + 8 000 × 80 o (0,64 Mo) + 0,05 Mo ≈ 5,73 Mo ; `S_pic` = 20 + 42 × 5,73 ≈ 261 Mo ; `R_max` = ⌊(300 − 20) / 5,73⌋ = 48 ; `R_70` = ⌊(350 − 20) / 5,73⌋ = 57. `S_fixe` ≈ 20 Mo est une estimation [J0].

Cible : `RETENTION_TARGET_RATIO × DB_QUOTA_BYTES` = 300 Mo (60 %). Seuil `degraded` : `DB_SIZE_WARN_RATIO × DB_QUOTA_BYTES` = 350 Mo (70 %).

**Conséquence.** Au préliminaire et au scénario bas, le pic reste sous la cible (≈ 39 Mo et ≈ 107 Mo de marge) : `R_max ≥ 42`, go. **Au scénario haut, le pic dépasse la cible de 60 %** (≈ 337 Mo, + 37 Mo, `R_max` = 37 < 42) et ne reste sous le seuil de 70 % que de ≈ 13 Mo (`R_70` = 43 j, un jour au-dessus de 42) : une saison de 35 j un peu plus chargée rendrait les passages `degraded` à son pic. **La règle D47 n'est pas changée** ; leviers chiffrés au scénario haut, à arbitrer en revue J0 sur `S_jour` mesuré (Q9) :
- **(b) `player_rankings` purgée plus tôt** (proposition, par exemple 7 jours glissants en gardant le dernier classement de chaque saison, ≈ 80 Ko) : la table passe de 42 × 0,64 ≈ 27 Mo à 7 × 0,64 ≈ 4,5 Mo au pic, soit ≈ 22 Mo gagnés → ≈ **315 Mo (63 %)**. Les rangs utiles aux statistiques restent dans `battles` (`rank_a`, `rank_b`, M15). Ce levier ne touche pas `battles` ni la purge par saison, mais seul il **ne suffit pas** à repasser sous 60 %.
- **(d) octets par combat** (architecte : index, remplissage) : avec (b), il faut ≤ ≈ 325 o par combat au lieu de 343 (− 5 %) pour un pic ≤ 300 Mo ((300 − 20 − 2,1 − 4,5) Mo / (42 × 20 000)).
- **(e) accepter la zone 60–70 %** au scénario haut, avec l'avertissement `days_to_warn` (M25) et le seuil `degraded` de 70 % comme gardes.

La revue J0 recalcule ce tableau sur `S_jour` mesuré à 3 h (J0-5, J0-10).

### 5.3 Archive brute (M16)
**MVP.** Environ 0,3 à 0,5 Ko compressé par combat nouveau, plus le classement et les manifestes. Pour ≈ 14 700 combats par jour : ≈ 4,5 à 7,5 Mo/jour [J0, mesure J0-11], quelle que soit la cadence (les combats nouveaux se répartissent sur plus de passages). Les fusions tolérantes de M11 ajoutent au plus un JSON pour ≈ 1,6 % des combats vus des deux côtés dans le même passage. Releases mensuelles `archive-AAAA-MM`, 248 assets par mois à 3 h.

**J0 (D17).** La sonde archive les **logs complets** dans la release `j0-probe` (≈ 16 Mo par passage mesurés, D33, contre 8 Mo estimés). La release est supprimable après J0.

---

## 6. Critères de réussite d'un passage et d'un jour (remplace « victoire / défaite / score »)
- **Passage :** statut `ok`, `degraded` ou `failed` selon M21.
- **Jour :** valide ou invalide selon M26.
- **Jalon MVP :** 7 jours valides consécutifs (§9.2).

## 7. Progression (remplace « progression et difficulté »)
La revue J0 (rapport final `docs/qa/FAISABILITE.md`) confirme ou modifie les valeurs [PROV] (`COLLECT_INTERVAL_H`, `SEASON_PURGE_GRACE_DAYS`) et tranche les points [J0] restants (`RETAINED_BATTLE_TYPES` et le type `unknown`, `crowns` absent, `MAX_CARD_LEVEL`, `MAX_REQUESTS_PER_SECOND`) ainsi que les leviers de quota de Q9. La spec passe alors en 2.3 si une valeur change. Ensuite : L33 (déduplication tolérante), T18 (config v2), T19 (Supabase), T20 (mise en service), 7 jours valides consécutifs.

---

## 8. J0 — Mesures exigées (rapport `docs/qa/FAISABILITE.md`)

**Protocole.** Sonde sur le Top 1000 complet, **toutes les heures pendant 48 h** (D10). Déclenchement par cron-job.org à la minute 17 (D38) ; ces passages sont enregistrés `manual`, et `probe analyze` reçoit une option pour traiter comme planifiés les passages `manual` postérieurs à une date donnée, créneau = heure pleine + 17 min (D41). Supabase n'est pas requis en J0. **Destinations (D17)** : mesures sur la branche orpheline **`j0-results`**, archive brute complète dans la release **`j0-probe`** ; l'analyse finale télécharge ces assets (`--raw-dir`, D32). **Colonnes inter-passages (D29)** : dans chaque `summary.json`, elles valent `null` (jamais 0) et sont listées dans `notes.deferred_to_analyze` ; `probe analyze` les calcule sur l'ensemble des passages. `merge_conflicts` n'y est compté qu'intra-passage. Les cadences de 2, 3, 4 et 6 h sont **simulées** en ne gardant qu'un sous-ensemble des passages horaires.

**Règles de verdict (D32).** Le verdict de J0-4 se fonde sur les taux **cumulés de toutes les séries** simulées d'une cadence. Les cas limites sont tranchés dans le tableau ; les seuils et tailles unitaires de ce tableau passent dans la config (architecte).

| # | Question à trancher | Mesure | Go | Go sous condition | No-go |
|---|---|---|---|---|---|
| J0-1 | Accès API depuis un runner via le proxy | Taux de 2xx sur toutes les tentatives | ≥ 99 % et 0 réponse 403, **ou** ≥ 99 % avec un 403 isolé | 95–99 % (ajuster M4/M5) | < 95 % ou 403 persistant → director |
| J0-2 | Classement lisible jusqu'à 1 000 | Taille, pages, champs, durée | 1 000 joueurs en ≤ 10 appels | < 1 000 joueurs (début de saison, `RANKING_MIN_SIZE`) | Endpoint indisponible |
| J0-3 | Contenu du battlelog | `BATTLELOG_CAPACITY` (30 observé, D33) ; valeur de `type` Path of Legends ; **nature des entrées `unknown`** ; `rejected_not_1v1` (≈ 0) ; causes de `rejected_malformed` ; `crowns` à 0 ; champs des cartes | Tous les champs de M7, M8, M14 identifiés et `unknown` expliqué | Niveaux ou variantes absents ; `unknown` contenant du Path of Legends → règle (a) revue | Pas de cartes ou pas de tags |
| J0-4 | **Fréquence suffisante ?** | Taux de trous et de manqués (M20) par cadence simulée | À **3 h** [PROV] : taux de trous ≤ 5 % **et** manqués ≤ 3 % | Seuils atteints seulement à 2 h, avec ≤ 1 500 min Actions/mois (≈ 1 080 à 2 h) → `COLLECT_INTERVAL_H = 2` ; sinon décision de l'humain | Seuils non atteints même à 2 h → director (perte documentée ou autre source). Si les seuils sont atteints dès 4 ou 6 h, le rapport le dit ; la cadence reste 3 h sauf décision de l'humain |
| J0-5 | **Volume réel** | Combats uniques par jour (après M11) ; distribution par joueur et par jour | Mesuré sur 2 jours complets | — | — |
| J0-6 | **Déduplication** | `cross_seen_rate` ; distribution de \|Δt\| entre les deux côtés (appariement par clé de combat dans une fenêtre de 120 s, revanches écartées) ; couronnes en miroir ; `merge_conflicts` après M11 | p99,9 de \|Δt\| ≤ `DEDUP_TIME_TOLERANCE_S` (2 s) et 0 conflit | p99,9 ≤ 60 s → `DEDUP_TIME_TOLERANCE_S` relevé à ce p99,9 (toujours bien sous l'écart entre deux combats) | Δt non borné ou decks incohérents → refonte de M9. Couronnes non miroir = conflit (D32) |
| J0-7 | **Durée d'une collecte** | p50 et p95 de `duration_s` et de la durée du job ; taux de 429 | p95 du job ≤ 10 min, 429 ≤ 1 % | p95 entre 10 et 30 min (D32) | > 30 min |
| J0-8 | **Minutes Actions** (repo privé) | Projection mensuelle à la cadence retenue (§4.7) | ≤ 1 500 min/mois | 1 500–2 000 → cadence revue (humain) | > 2 000 sans alternative |
| J0-9 | **Retard du déclencheur** | p50, p95 et max de `cron_delay_s` ; **taux** de créneaux manqués (D32) | p95 ≤ 30 min et 0 créneau manqué | p95 > 30 min, ou taux de créneaux manqués ≤ 5 % | Taux de créneaux manqués > 5 % |
| J0-10 | **Taille de la base** | Octets par combat ; `S_jour` à 3 h ; `S_fixe` si mesurable ; `S_pic` à 42 j, `R_max` et `R_70` (§5.2) | `S_pic` ≤ 60 % du quota (`R_max ≥ 42`) | 60 % < `S_pic` < 70 % (`R_max` < 42 ≤ `R_70`) → leviers de Q9 (humain) : d'abord (b) `player_rankings` 7 j, puis (d) octets par combat, ou (e) accepter la zone ; le scénario haut préliminaire (≈ 337 Mo, 67 %, `R_max` = 37) tombe ici | `S_pic` ≥ 70 % (`R_70` < 42) : chaque saison de 35 j rendrait les passages `degraded` à son pic → humain (D47 à revoir : délai de grâce plus court, Pro écarté par D31) |
| J0-11 | Archive brute | Mo compressés par jour de l'archive M16, par recompression | ≤ 5 Mo/jour | 5–10 Mo/jour | > 10 Mo/jour → revoir le contenu |
| J0-12 | Rotation du classement | `players_entered` et `players_left` par tranche de 3 h (M24) | Mesuré | — | — |

Le rapport donne pour chaque question le chiffre, la taille d'échantillon, la période et la conclusion. Il confirme ou propose les valeurs [PROV].

---

## 9. Périmètre et critères d'acceptation

### 9.1 J0 — Faisabilité
Périmètre : M1, M4, M5, M7, M8, M9, M11 (mesure), M16 (mesure), M17–M20, M22–M25 (mesure), sans Supabase obligatoire.

- [ ] Un passage complet s'exécute depuis un runner GitHub Actions via le proxy, sans secret dans le code ni dans les logs.
- [ ] Les 48 passages horaires sont exécutés, ou l'écart est documenté avec sa cause.
- [ ] `docs/qa/FAISABILITE.md` répond aux questions J0-1 à J0-12 avec des chiffres **mesurés**, la taille d'échantillon et une conclusion pour chacune, selon les règles de verdict du §8 (D32).
- [ ] Tous les points [J0] sont tranchés ou explicitement reportés ; les valeurs [PROV] (`COLLECT_INTERVAL_H = 3`, `SEASON_PURGE_GRACE_DAYS = 7`) sont confirmées ou remplacées, avec `S_pic` à 42 j, `R_max` et `R_70` calculés (§5.2) et, si `S_pic` > 60 %, le levier de Q9 retenu.
- [ ] Les valeurs proposées pour `BATTLELOG_CAPACITY`, `RETAINED_BATTLE_TYPES`, `MAX_REQUESTS_PER_SECOND`, `DEDUP_TIME_TOLERANCE_S` et `MAX_CARD_LEVEL` figurent dans le rapport.
- [ ] Les mesures sont sur `j0-results` et l'archive complète dans `j0-probe` (D17), ou l'écart est documenté.
- [ ] Les colonnes inter-passages des `summary.json` valent `null` et sont listées dans `notes.deferred_to_analyze` (D29).
- [ ] Les passages déclenchés par cron-job.org sont traités comme planifiés par `probe analyze` (D41) : J0-9 porte sur eux.
- [ ] Recalculer `battle_id` deux fois depuis `j0-probe` donne exactement les mêmes ids que ceux publiés (déterminisme, P2).
- [ ] Test unitaire : la chaîne hachée par M9 pour l'exemple vaut exactement `v1|2026-11-10T18:32:45Z|pathOfLegend|#20RJ8YQ|#9CQ2U8LG`, quel que soit l'ordre des tags.
- [ ] `rejected_not_1v1` est reporté ; s'il n'est pas ≈ 0, les entrées sont décrites (D18).
- [ ] Le rapport dit si l'API omet `crowns` à 0 et identifie les entrées `unknown` (D21, D33).
- [ ] Tests unitaires des rejets `rejected_malformed` de D21, du plafond de backoff, du seau sans rafale et du coupe-circuit limité aux premiers appels (D22), tels qu'en v1.2.
- [ ] Chaque passage de sonde publie `job_started_at` et `job_finished_at` sur `j0-results` (D20).

### 9.2 MVP — Collecte fiable
Périmètre : M1–M27 (M6 en clé seulement), tables `battles`, `players`, `player_rankings`, `collection_runs`, `quality_daily`, archive brute.

- [ ] **7 jours UTC consécutifs valides** au sens de M26 : chacun compte au moins `COLLECT_RUNS_PER_DAY_MIN` passages `ok` (7 sur 8 à 3 h, D45) et aucun écart de plus de `COLLECT_MAX_GAP_H` (7 h) entre deux passages planifiés réussis, rejeux exclus.
- [ ] **0 doublon** : `quasi_duplicates = 0` et `merge_conflicts = 0` sur les 7 jours. Deux requêtes du QA indépendantes du code renvoient 0 ligne : (a) même paire, même type, mêmes decks, \|Δt\| ≤ 120 s ; (b) même paire, même type, **\|Δt\| ≤ 2 s, decks quelconques**.
- [ ] **Invariant M9** : pour toutes les lignes de `battles`, `battle_id` recalculé depuis (`battle_time`, `battle_type`, `tag_a`, `tag_b`) est égal à la valeur stockée.
- [ ] **Couverture ≥ 90 %** à chaque passage `ok`/`degraded` des 7 jours ; moyenne et minimum reportés.
- [ ] **Aucun trou non signalé** : chaque créneau manqué, chaque passage `degraded`, `failed` ou `abandoned` et chaque joueur en trou probable apparaît dans `collection_runs` ou `quality_daily`. Le QA confronte les exécutions GitHub aux lignes de `collection_runs` par `(gh_run_id, gh_run_attempt)`, et les exécutions cron-job.org (historique du service) aux passages `schedule`. Une exécution sans ligne est acceptée si et seulement si son job porte l'annotation `::notice::` de passage redondant (M3) et que le créneau cité est bien honoré par une ligne (D48).
- [ ] **Passage redondant (M3)** : un passage `schedule` lancé sur un créneau déjà honoré ne fait aucun appel API, n'écrit aucune ligne ni archive, sort en code 0 avec `::notice::` ; un passage `manual` sur le même créneau tourne normalement ; tests sur stockage simulé.
- [ ] **Jour valide (D45)** : test d'un jour avec 7 passages `ok` et un créneau isolé manqué → valide ; deux créneaux consécutifs manqués → écart > 7 h, invalide ; 6 passages `ok` → invalide.
- [ ] Taux de joueurs en trou ≤ 5 % et taux de combats manqués ≤ 3 % chaque jour.
- [ ] **Idempotence** : relancer un passage juste après un autre insère seulement les combats réellement nouveaux ; réinjecter les mêmes réponses archivées insère 0 ligne.
- [ ] **Reproductibilité (P1, P2)** : la reconstruction de `battles` depuis l'archive d'au moins un jour donne le même ensemble de `battle_id` et les mêmes colonnes. Seuls les `merge_conflicts` avec des passages antérieurs peuvent différer (D42).
- [ ] Un rejeu porte `notes.replay_of`, n'apparaît dans aucun indicateur de M22, M23 ni M26, et un rejeu d'archive sans `meta.http` remplit `notes.replay_meta_missing` (D35, D42).
- [ ] Un passage `manual` a `scheduled_at` et `cron_delay_s` vides ; un `workflow_dispatch` avec `inputs.trigger = schedule` a `trigger = schedule` et `cron_delay_s` renseigné (D34, D40).
- [ ] Tests du calendrier (M22) : un passage n'honore qu'un créneau ; un passage `failed` ou manuel honore un créneau sans fermer d'écart ; un écart ouvert jusqu'à `now` est compté ; aucun écart avant le premier passage du service (D26, D32).
- [ ] Orientation canonique vérifiée sur 50 combats : `tag_a < tag_b`, `winner` cohérent, decks de 8 ids triés.
- [ ] Seuls les combats de `RETAINED_BATTLE_TYPES` en 1v1 sont en base ; entrées ignorées comptées par type.
- [ ] `db_size_bytes` renseigné à chaque passage ; `days_to_warn` publié chaque jour (vide si croissance ≤ 0). Un test montre qu'à 70 % exactement le passage est `degraded` et qu'à 90 % avant écriture il est `failed` sans rien écrire dans `battles`.
- [ ] Bornes du §4.6 et cas `t_new = t_old` de M20 testés comme en v1.2 ; chaque cause `fatal` du §4.6, dont `missing_token` et `internal_error`, donne `failed`.
- [ ] Classement : un échec sur la 2e page donne `failed` (`ranking_unreadable`) ; un tag en double est lu une fois et `players_targeted` compte les tags distincts (D27).
- [ ] Échéance : sur horloge simulée, l'échéance atteinte au milieu des battlelogs rend les réponses partielles, aucune requête ne part après, le passage est `failed` (`run_timeout`) et les réponses reçues sont archivées (D27).
- [ ] `timeout-minutes` des jobs de sonde et de collecte > `RUN_TIMEOUT_MIN` (D29).
- [ ] Les valeurs dérivées du §4.7 sont vérifiées par formule dans `tests/test_config.py`.
- [ ] Chaque ligne avec `gh_run_id` a un `job_finished_at`, ou l'absence est expliquée ; minutes Actions calculées depuis la durée du job (D20) et reportées sur les 7 jours avec la projection.
- [ ] Migration en `COLLATE "C"` sur les 4 colonnes de tag, vérifiée comme en v1.2 (D19).
- [ ] La table `players` ne contient ni nom ni autre donnée de profil.
- [ ] **Calendrier des saisons (M27)** : `debut` vaut 2026-11-02T08:00Z, 2026-12-07T08:00Z, 2027-01-04T08:00Z et 2027-02-01T08:00Z (1er du mois un lundi) ; un combat du 2026-12-07T07:59:59Z appartient à la saison de novembre, un combat à 08:00:00Z à celle de décembre ; `RETENTION_DAYS = SEASON_MAX_DAYS + SEASON_PURGE_GRACE_DAYS = 42` vérifié par formule.
- [ ] **Coupure par saison (M27)** : à `now` = 2026-12-14T00:17Z, `C` = 2026-11-02T08:00Z (la purge du jour tourne et ne supprime rien de novembre) ; à `now` = 2026-12-14T07:59:59Z, `C` est inchangée ; à `now` = 2026-12-14T09:17Z, `C` = 2026-12-07T08:00Z et une 2e purge du même jour (coupure changée) supprime toute la saison de novembre dans `battles` et `player_rankings` ; jamais de purge partielle d'une saison ; une nouvelle exécution à coupure égale supprime 0 ligne ; `notes.retention` n'est écrit que par les passages qui exécutent la purge. Même contrôle sur l'exemple de T26 (2026-11-09 : `C` = 2026-10-05T08:00Z à 00:17, 2026-11-02T08:00Z à 09:17).
- [ ] **Âge max en base (M27)** : sur stockage simulé avec des passages toutes les 3 h, le plus ancien `battle_time` en base n'a jamais plus de 42 j + un intervalle de collecte.
- [ ] **Conservation (M27)**, par tests sur stockage simulé : une ligne avec `battle_time < C` est supprimée, une ligne à `C` exactement est gardée ; `quality_daily` et `collection_runs` sont intactes après purge ; une ligne dont le passage créateur n'a pas d'`archive_ref` n'est pas supprimée et un avertissement est émis ; une observation antérieure à `C` n'est ni insérée ni fusionnée et est comptée dans `notes.retention_skipped` ; un jour antérieur à `C` n'est pas recalculé par `tracker.quality`.

### 9.3 Lot L33 — Déduplication tolérante (D39)
Tests sur stockage simulé, avec `DEDUP_TIME_TOLERANCE_S = 2`. Chaque cas est joué deux fois, logs lus dans un ordre puis dans l'ordre inverse, avec un résultat identique.

- [ ] **Même passage, Δt = 1 s** : A voit le combat à `t + 1`, B à `t` → 1 ligne, `battle_time = t`, `battle_id = id(t, …)`, `seen_by_a = seen_by_b = true`, `battles_new = 1`, `battles_dup_intra_run = 1`, `cross_seen = 1`, `notes.dedup.time_shift_merges = 1`, `dt_hist = {"1": 1}`.
- [ ] **Bornes** : Δt = 2 s → 1 ligne ; Δt = 3 s → 2 lignes (et, decks identiques, `quasi_duplicates = 1`, passage `degraded`).
- [ ] **Passages différents, côté tardif plus ancien** : passage 1, seul A vu à `t + 1` → ligne `id(t + 1, …)` ; passage 2, B vu à `t` → 0 insertion, `battle_id` et `battle_time` (`t + 1`) inchangés, `seen_by_b = true`, `battles_dup_prev_runs = 1`, `time_shift_merges = 1`.
- [ ] **Passages différents, côté tardif plus récent** : passage 1 à `t`, passage 2 à `t + 2` → 0 insertion, ligne `id(t, …)` inchangée.
- [ ] **Revanche** : même paire et même type à `t` et `t + 90` s → 2 lignes, aucune fusion ; idem à `t + 60` s avec des decks différents.
- [ ] **Clé** : même paire et même heure mais `type` différent → 2 lignes.
- [ ] **Conflit** : deux observations à Δt = 1 s avec des decks différents → 1 ligne (première version, ancre), `merge_conflicts = 1`.
- [ ] **Ambiguïté** : lignes existantes à `t − 2` et `t + 2`, observation à `t` → rattachement à `t − 2`, `notes.dedup.ambiguous = 1`.
- [ ] **Recherche par clé primaire** : la recherche en base n'utilise que `get_battles(ids)` sur les 5 candidats par heure distincte ; aucune insertion avant la fin de cette recherche.
- [ ] **Archive et rejeu** : un combat nouveau vu des deux côtés à Δt = 1 s dans le même passage a ses deux JSON archivés ; le rejeu de l'archive sur une base vide redonne la même ligne (même `battle_id`, même `battle_time`, mêmes `seen_by_*`) ; le rejeu sur la base remplie insère 0 ligne.
- [ ] **Invariant M9** vérifié sur toutes les lignes produites par ces tests.
- [ ] Sur les données réelles de J0 (`j0-results`), le nombre de combats uniques recalculé avec M11 baisse du nombre de paires à Δt = 1 s (131 sur l'échantillon préliminaire), et la requête (b) du §9.2 renvoie 0.

### 9.4 Archivage de saison — jalon v0.2.1 (hors MVP) (D46, D47)
- **Intention** : après la purge d'une saison par M27, garder en base l'essentiel de cette saison Clash Royale (résultats compacts de fin de saison), pour que l'historique statistique survive à la purge.
- **Fenêtre d'archivage** : entre la fin de la saison (`debut(s + 1)`, lundi 08:00 UTC) et sa purge (premier passage après `debut(s + 1)` + 7 j, M27), soit 7 jours au moins. Les combats tardifs de la saison arrivent surtout dans les premiers passages après le reset ; l'heure de déclenchement de l'archivage dans cette fenêtre sera fixée au cadrage.
- **Dépendance** : s'appuie sur les agrégats de v0.2 (usage et winrate par carte et par segment) ; ne peut être spécifié qu'une fois ces agrégats définis.
- **Contrainte** (s'appliquera avec v0.2.1 ; absente du MVP) : une fois v0.2.1 en place, la purge M27 ne doit **jamais** supprimer une saison non archivée. Comme la purge se fait par saison entière, la garde est simple : saison `s − 1` non archivée → `C` reste à `debut(s − 1)`, `::warning::` à chaque passage et mention dans `notes.retention`. Chaque jour de retard ajoute ≈ un `S_jour` au pic (≈ 7,55 Mo au scénario haut, soit ≈ 1,5 point de quota) ; le seuil de 70 % de M25 reste la garde finale.
- Contenu, format et coût en quota seront spécifiés au cadrage de v0.2.1. Rien n'est construit au MVP ; l'archive M16 permet de recalculer après coup les saisons purgées avant v0.2.1.

### Plus tard
- **v0.2 :** usage et winrate par carte et par segment, plafond M6 appliqué, moyennes 3/7/14 j, signaux RISING/FALLING/ANOMALY avec échantillon minimal, snapshot JSON, rapport Claude. Les agrégats quotidiens de v0.2 doivent être calculés avant que M27 ne purge les combats concernés, ou recalculés depuis l'archive.
- **v0.2.1 :** archivage de saison (§9.4, D46).
- **v0.3 :** archétypes et variantes de deck (`deck_hash`, variantes), co-occurrence P(B|A), NEW_DECK_EMERGING, alertes Discord.
- **v0.4 :** site Next.js sur Vercel, en lecture seule sur Supabase (RLS).
- **v1 :** prédiction J+7 et backtest sur ≥ 4 semaines.

---

## 10. Questions ouvertes
1. ~~Destination de l'archive brute~~ — fermée en v1.1 (D9, D17).
2. **Joueurs sortants** (M24) : pas de relecture au MVP (D13), réévaluation en revue de jalon.
3. **Début de saison** : des jours à moins de 900 joueurs (passages `degraded`) comptent-ils pour les 7 jours du MVP ? Par défaut : non, car ces passages `degraded` ne comptent pas dans `runs_ok`, qui exige 7 passages `ok` (D45). Le reset a lieu le premier lundi à 08:00 UTC (D49) : ce jour-là compte 3 créneaux avant le reset (00:17, 03:17, 06:17).
4. **Niveaux en Path of Legends** (M14) [J0] : plafonnés ou normalisés ? Si oui, M14 peut être retiré.
5. **Rang au moment du combat** (M15) : l'approximation à 3 h est-elle acceptable pour la segmentation en v0.2 ? Par défaut : oui.
6. ~~404 et coupe-circuit~~ — fermée : les 404 ne sont pas des échecs pour le coupe-circuit (D24).
7. **`crowns` omis à 0** (M7, D21, D24) [J0] : décision du director en revue de J0.
8. ~~Strictesse du jour valide à 3 h~~ — fermée en v2.2 (D45 (1)) : au moins 7 passages `ok` sur 8 (`COLLECT_SLOTS_MISSED_TOLERATED = 1`) et écart max `COLLECT_MAX_GAP_H = (1 + tolérés) × I + tolérance / 60` = 7 h (§4.7).
9. **Conservation et quota** (M27, §5.2) : la règle est fixée par saison (D47) et n'est pas en question. Au pic de 42 j, le scénario haut donne ≈ 337 Mo (67 %, `R_max` = 37 < 42). Si la mesure J0 le confirme (60 % < `S_pic` < 70 %), leviers dans l'ordre : (b) `player_rankings` purgée plus tôt, par exemple 7 j glissants (≈ 22 Mo gagnés, → ≈ 315 Mo, 63 %) ; (d) octets par combat ≤ ≈ 325 o, avec (b) → ≤ 300 Mo ; (e) accepter la zone 60–70 % sous la garde de M25 ; (c) passer en Pro, écarté par D31. Si `S_pic` ≥ 70 %, D47 est à revoir par l'humain. Décision de l'humain en revue J0.
10. ~~Cron de secours et passage redondant~~ — fermée en v2.2 (D45 (3), D48) : un passage `schedule` dont le créneau est déjà honoré s'arrête à l'étape 0, sans appel API ni ligne `collection_runs`, avec `::notice::` (M3) ; le contrôle QA du §9.2 accepte ces exécutions sans ligne.
11. ~~Durée réelle d'une saison et marge de 35 j~~ — fermée en v2.2 (D47, D49) : une saison de 5 semaines est couverte par la purge par saison entière, 7 jours après le reset suivant (42 j au plus en base).
12. **Heure du reset** (M27, D49) : 08:00 UTC selon l'humain. À confirmer par observation au reset du 2026-12-07 (classement vide ou partiel à 09:17 et non à 06:17, changement de `season_id` [J0]). Si l'heure diffère, seule `SEASON_RESET_HOUR_UTC` change.

## 11. Journal des modifications
| Version | Date | Changement | Raison | Décision liée |
|---------|------|------------|--------|---------------|
| 1 | 2026-11-12 | Création : sources, combat retenu, identifiant et déduplication, modèle compact, règles de collecte, métriques de qualité M1–M26, mesures J0 avec seuils go/no-go, critères d'acceptation J0 et MVP | Lot L2, cadrage J0 et MVP | D1, D3, D4, D5, D6, Q3, Q4, Q6 |
| 1.1 | 2026-11-13 | M9 : format exact de la chaîne hachée et exemple. M8 : ordre des tags = octets ASCII. M7 : ordre des tests, `rejected_not_1v1` garde-fou. M13 : `DECK_HASH_BYTES`. M16, §5.3, §8 : releases `archive-AAAA-MM`, `j0-probe`, `j0-results`. §5.1 aligné sur la migration. §5.2 : 343 o/combat. | Lot L3b | D9, D14, D15, D16, D17, D18 |
| 1.2 | 2026-11-13 | `COLLATE "C"`, `job_finished_at`, rejets D21, seau sans rafale, plafond de backoff absolu, coupe-circuit sur les premiers appels, 404 hors échecs, cas `t_new = t_old`, causes `fatal`, §4.6. | Lots L9 et L10 | D19, D20, D21, D22, D23 |
| 2.0 | 2026-11-14 | Déduplication tolérante ±2 s (M9, M11, M12, M19, §9.3) ; cadence 3 h provisoire et seuils dérivés par formule (M3, §4.7, M22, M26) ; déclencheur externe `workflow_dispatch` `trigger = schedule` (M3) ; conservation 60 j provisoire et purge (M27, §5.2) ; calendrier M22 et M26 précisés ; classement partiel `failed` et tags en double (M1) ; causes `fatal` et échéance (M21) ; `players_new`, `cross_seen`, M25 avant/après ; archive M16 enrichie et précisée à la baisse, rejeux exclus de M22, M23, M26 ; `BATTLELOG_CAPACITY = 30` et type `unknown` ; règles J0 (`null`, verdicts, passages cron-job.org) ; `ROLLING_DAYS`, `DAYS_PER_MONTH` ; archivage des saisons hors MVP (§9.4). Détail en tête du document. | Lot L36 (T18) : reporter les arbitrages depuis la v1.2 et les mesures préliminaires de J0 | D26, D27, D29, D31, D32, D33, D34, D35, D38, D39, D40, D41, D42, D44 |
| 2.1 | 2026-11-14 | `RETENTION_DAYS = 35` [PROV] au lieu de 60 (M27, §1, §5.2 recalculé : ≈ 220 Mo, 44 % au préliminaire ; 57 % au scénario haut) ; J0-10 rebornée (go ≥ 35, sous condition 31–34, no-go < 31) ; Q9 reformulée, Q11 ajoutée (saison de 5 semaines) ; §9.4 remplacée par « Archivage de saison — jalon v0.2.1 (hors MVP) » avec la contrainte sur M27 ; v0.2.1 dans « Plus tard ». | Lot L38 : conserver les combats bruts le temps d'une saison, archivage de fin de saison reporté à v0.2.1 | D46 |
| 2.2 | 2026-11-14 | Saison = premier lundi du mois 08:00 UTC (M27) ; purge par saison entière quand la suivante a 7 j (`SEASON_PURGE_GRACE_DAYS = 7` [PROV]), au premier passage après 00:00 UTC et au premier passage après un changement de coupure ; `RETENTION_DAYS = 42` réduite à une borne de dimensionnement ; §5.2 recalculé au pic de 42 j (≈ 261 Mo, 52 % au préliminaire ; ≈ 337 Mo, 67 % au scénario haut, levier (b) proposé) ; J0-10 : go si `R_max ≥ 42` ; garde v0.2.1 par saison (§9.4) ; jour valide 7/8 et écart max 7 h (§4.7, M26) ; passage redondant arrêté à l'étape 0 sans ligne, accepté par le QA (M3, §9.2) ; cron de secours à 6 h ; `notes.retention` (§5.1) ; Q8, Q10, Q11 fermées, Q12 ajoutée. Détail en tête du document. | Lot L39 : reporter les arbitrages D45 à D49 | D45, D46, D47, D48, D49 |
