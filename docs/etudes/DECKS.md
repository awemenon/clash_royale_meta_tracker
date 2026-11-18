# Étude — Exploiter les decks sur le site et dans les statistiques

> Lot **L81**, décision **D97**. Auteur : game-designer. Date : 2026-11-18.
> Statut : **étude sans engagement**. Rien ici n'entre dans `docs/GDD.md` (v2.11) tant que le director n'a pas tranché, que l'humain n'a pas répondu aux questions (§6) et que le jalon v0.3 n'est pas ouvert.
> Volet technique : `docs/etudes/DECKS_TECHNIQUE.md` (game-architect, L82), **pas encore écrit au moment de cette étude**. Tous les volumes réels sont marqués **[À MESURER]** et laissés à L82. Les seuls nombres donnés sans cette marque sont des **plafonds arithmétiques** tirés des règles existantes (M30 : 10 combats par joueur et par jour), pas des mesures.
> Volet parcours et maquettes : ui-designer, après cette étude et L82 (D97 (3)).

## 0. Cadre

**Ce qui existe.** Chaque combat retenu porte `deck_a`, `deck_b` (`int[8]` triés, M8), `deck_hash_a`, `deck_hash_b` (M13, variantes exclues du hash) et `variants_a/b` (M14 : normale, évolution, héros). Le référentiel `data/cards/catalog.json` (ARCHITECTURE §11.3) donne pour chaque carte `id`, `name`, `rarity`, `elixirCost`, `maxLevel`, `maxEvolutionLevel`, icônes. Les statistiques de cartes (M28–M48) comptent déjà des **côtés** de combat (decks comptés, M28) par segment et par jour.

**Ce que la vision impose.**
- Intention : repérer avant tout le monde « les cartes **et les decks** qui montent ». Les decks sont dans la vision, pas une extension.
- **P2** : tout chiffre de deck, d'archétype ou de paire est calculé par `tracker.analyze`, déterministe et rejouable ; le site affiche, trie, filtre. Aucun LLM ne regroupe, ne nomme ni ne classe les decks.
- **P3** : un signal de deck porte son échantillon et ne paraît pas sous le seuil. Les decks exacts sont rares : c'est le risque principal de bruit.
- **Anti-objectif « pas de suivi de joueurs »** : un deck rare, en Top 100, sur un jour, désigne un joueur. Les garde-fous du §4 sont une condition de publication, pas une option.

**Conventions de ce document.**
- `J…` : besoins visiteur. J17 et J18 sont détaillés ; **J24 à J31 sont des numéros provisoires**, à confirmer à l'intégration dans le GDD.
- `DK1…` : règles candidates (futures `M…`, numérotées à partir de M49 lors de l'intégration).
- Clés de config : noms **provisoires**, préfixe `DECK_`, `ARCH_`, `PAIR_` ; `[CAL]` = valeur de départ à calibrer sur ≥ 14 jours (critère de sortie v0.3 de la roadmap).
- Les écrans cités (S3…) ne le sont que pour situer un besoin : le parcours appartient au ui-designer.

---

## 1. Besoins visiteur

### 1.1 Tableau

| ID | Le visiteur doit pouvoir… | Informations nécessaires et niveau de confiance | Quand, fréquence | Pilier(s) | Étape (§5) |
|----|---------------------------|--------------------------------------------------|------------------|-----------|------------|
| **J17** (détaillé) | **voir quels archétypes dominent, montent et chutent dans un segment** (Top 100, 500, 1000), sur une fenêtre | par archétype : nom (généré, DK5), usage avec intervalle, nombre de joueurs distincts (borné, §4), écart de winrate à la référence avec intervalle (winrate brut en secondaire, D56), delta d'usage en points ; signaux ARCH_RISING / ARCH_FALLING (DK9) avec `n = A1 / N1` ; `top100_lead` ; « rien au-dessus des seuils » distinct de « pas encore calculable » (comme M46) | après J1 ; **chaque visite** une fois v0.3b livrée | P3, P2 | v0.3b |
| **J18** (détaillé) | **voir, depuis une carte, quelles cartes l'accompagnent** et comment ces associations évoluent | pour la carte A et chaque compagnon B : P(B\|A) avec intervalle, lift, `n_AB / n_A`, P(B) du segment en contexte ; delta de P(B\|A) en nombre signé, sans couleur (M38) ; aucun signal de paire tant que DK11 n'est pas validé | depuis J5, J6 ; **souvent** | P3, P2 | v0.3a |
| J24 | **comprendre ce qui distingue un archétype** des autres | noyau (cartes présentes dans ≥ 90 % de ses decks), cartes flexibles avec leur part, carte(s) de victoire si le référentiel existe (Q41), constitution moyenne (DK7), deck pivot ; cartes les plus caractéristiques par lift | depuis J17 ; **souvent** | P2 | v0.3b |
| J25 | **voir les variantes d'un archétype ou d'un deck**, et laquelle réussit | pour chaque variante publiable (§4) : différence au deck pivot (« − X, + Y »), part dans l'archétype, usage, écart de winrate avec intervalle ; les variantes sous le seuil regroupées en « autres variantes (k decks, n = …) » | depuis J24 ; **souvent** | P3 | v0.3b (liste), v0.4 (page deck) |
| J26 | **voir les nouveaux decks qui émergent** (NEW_DECK_EMERGING) | archétype, date d'apparition dans le registre, usage avant → après, `n`, joueurs distincts ; et, à part, les variantes qui prennent le dessus dans un archétype existant (VARIANT_SHIFT, DK10) | avec J1 ; **chaque visite** | P3 | v0.3c |
| J27 | **voir, depuis une carte, les archétypes qui la jouent** | pour la carte A : part de ses apparitions dans chaque archétype (`A_{A,X} / A_A`), part de l'archétype qui joue A, écart de winrate de l'archétype ; « hors archétype » visible | depuis J5, J6 ; **souvent** | P2, P3 | v0.3b |
| J28 | **comprendre comment se construit un deck qui gagne** dans un segment | répartition des decks par tranche de coût moyen, de cycle, de nombre de sorts et de bâtiments (DK7), avec usage et écart de winrate par tranche et leurs intervalles ; aucune phrase de causalité (« lourd = fort ») : c'est une description | **rare** à **souvent** | P2, P3 | v0.3b (agrégats), v0.4 (lecture) |
| J29 | **reprendre un deck pour le jouer** | les 8 cartes du deck (icônes, noms, coût), et, si l'humain l'accepte, un lien d'import vers le jeu (Q45) | depuis J24, J25 ; **souvent** | — (usage, pas de pilier propre) | v0.4 |
| J30 | **comprendre la méthode des decks** : deck exact, archétype, variante, co-occurrence, lift, seuils de publication et leur raison (vie privée) | définitions du §2 en clair, seuils lus dans le snapshot (comme S4), limites (§2.7) | première visite, doute ; **rare** | P2, P3 | v0.3a (co-occurrence), étendu à chaque étape |
| J31 | voir contre quels archétypes un archétype gagne ou perd (affrontements) | matrice archétype × archétype avec écart et `n` | **plus tard** (volume quadratique, [À MESURER]) | P3 | hors v0.3 et v0.4 (Q48) |

Les besoins J3 (fraîcheur), J9 (fiabilité sur place), J10 (écart avant winrate brut), J13 (vues adressables), J14 (accessibilité) **s'étendent tels quels** à toute vue de deck, d'archétype ou de paire : aucune nouvelle règle, mêmes textes.

### 1.2 Ce que ces besoins ne sont pas
- Pas de « meilleur deck du jour » unique : le tri par défaut d'une liste d'archétypes est l'usage (comme S2 pour les cartes), jamais le winrate.
- Pas de page « deck d'un joueur », ni de deck rattaché à un rang, un nom ou un tag.
- Pas de type de deck rédigé par Claude : un archétype est nommé par une règle fixe (DK5).

---

## 2. Définitions candidates

### 2.1 Deck exact
**Définition.** Les 8 ids triés ; identifiant `deck_hash` (M13). Les évolutions et héros n'entrent pas dans l'identité (M13, M31), ils restent une information secondaire (`evo_share` par carte dans le deck).

| Avantages | Limites |
|---|---|
| Existe déjà, déterministe, sans paramètre. | **Rare** : la plupart des decks exacts ne sont joués que par un ou deux joueurs [À MESURER : nombre de decks distincts par jour et par segment ; part des côtés couverts par les decks qui passent le seuil de publication]. |
| Ce que le visiteur copie et joue (J29). | Concentré sur peu de joueurs : un joueur reste souvent sur son deck, jusqu'à 10 côtés par jour (M30), 70 sur 7 jours. Usage d'un deck exact ≈ préférence de quelques joueurs, pas méta. |
| | Un swap d'une carte crée un autre deck : la tendance d'une idée se disperse entre ses variantes. |

**Recommandation.** Unité de **publication** (variante, page deck en v0.4), **pas** unité de signal principale.

### 2.2 Archétype — trois options

Distance entre deux decks : `d(X, Y) = 8 − |X ∩ Y|` (nombre de cartes à changer). `d ≤ 2` ⇔ au moins 6 cartes communes.

| Option | Règle | Avantages | Limites |
|---|---|---|---|
| **(a) Carte de victoire + noyau** | archétype = carte(s) de victoire du deck (référentiel tenu à la main) + les N cartes les plus fréquentes avec elle | lisible, proche du vocabulaire des joueurs | demande un **référentiel tenu à la main** (≈ 25–35 cartes, à mettre à jour à chaque nouvelle carte) ; une même carte de victoire couvre des decks très différents (trop grossier) ; un deck à deux cartes de victoire ou sans carte de victoire claire est ambigu ; le noyau varie d'un jour à l'autre, l'identité de l'archétype aussi |
| **(b) Pivot à distance ≤ D** (recommandée) | registre de decks pivots ; un deck appartient au pivot le plus proche à `d ≤ ARCH_MAX_DISTANCE` (DK2, DK3) | **entièrement tiré des données**, sans référentiel ; déterministe ; identité stable (le hash du pivot) ; la variante se définit naturellement (écart au pivot) ; la création d'un pivot **est** l'émergence (J26) | dépend de l'ordre d'apparition (registre en ajout seul) ; un deck à `d = 2` de deux pivots se départage par règle ; les decks « hors archétype » existent [À MESURER : part des côtés couverts à D = 1 et D = 2] ; nom à générer (DK5) |
| **(c) Règles de style** (cycle, beatdown, contrôle, siège, appât…) | règles écrites sur des rôles de cartes (tank, sort, bâtiment de victoire…) | parle aux joueurs | **référentiel de rôles subjectif** et lourd ; règles discutables, donc chiffres discutables (P2 fragilisé) ; trop peu de catégories pour repérer un deck qui monte (P3) |

**Recommandation : (b), D = 2**, avec deux compléments optionnels qui ne changent pas l'appartenance :
- la **carte de victoire** (option (a)) sert seulement au **nom** et à un filtre, si l'humain accepte un référentiel tenu à la main (Q41) ;
- le **profil d'élixir** (rapide, moyen, lourd, DK7) remplace l'option (c) comme « type de deck » objectif, calculé sur l'API seule.
D = 1 serait trop étroit (un swap de sort sépare deux archétypes) ; D = 3 regroupe des decks à 5 cartes communes, souvent de styles différents. À confirmer sur mesures [À MESURER : couverture et nombre d'archétypes à D = 1, 2, 3].

### 2.3 Variante (de deck)
**Définition.** Un deck exact rattaché à un archétype ; décrit par sa différence au pivot (`− cartes du pivot absentes`, `+ cartes ajoutées`), calculée et publiée par `analyze`.
**Attention au vocabulaire** : le GDD appelle déjà « variantes » les évolutions et héros d'une carte (M14, M31). Proposition : « **variante** » pour les decks, « **évolution / héros** » pour les cartes, partout dans les textes du site (Q42).

### 2.4 Constitution d'un deck

| Grandeur | Définition | Source | Remarque |
|---|---|---|---|
| Coût moyen | moyenne des `elixirCost` des 8 cartes, 1 décimale | **API `/cards`** | une carte sans `elixirCost` (cas du Miroir, à vérifier par L82) est exclue de la moyenne et le deck marqué `elixir_partial` |
| Cycle | somme des 4 plus petits `elixirCost` | **API** | même exclusion |
| Champions | nombre de cartes de rareté `champion` | **API** (`rarity`) | |
| Évolutions, héros | nombre de cartes jouées en évolution / héros (M14) | **battlelog** | information secondaire, absente si `variants_x` vide |
| Sorts / bâtiments / troupes | nombre de cartes de chaque type | **API indirecte** : préfixe d'id (26… troupe, 27… bâtiment, 28… sort) — **convention à vérifier** par L82 sur le catalogue complet ; sinon référentiel à la main | si la convention tient, aucun référentiel manuel |
| Carte(s) de victoire | nombre et liste | **référentiel à la main** `ARCH_WIN_CONDITION_IDS` (Q41) | optionnel |
| Rôles (tank, défense aérienne, petit sort…) | — | référentiel à la main, subjectif | **non recommandé** en v0.3 et v0.4 |
| Profil d'élixir | rapide si coût moyen ≤ `DECK_ELIXIR_FAST_MAX`, lourd si ≥ `DECK_ELIXIR_HEAVY_MIN`, moyen sinon | dérivé de l'API | `DECK_ELIXIR_FAST_MAX = 3.0`, `DECK_ELIXIR_HEAVY_MIN = 4.3` [CAL : à placer sur les quantiles mesurés, [À MESURER] p10 / p90 du coût moyen] |

### 2.5 Co-occurrence
Pour un segment `S`, une fenêtre `w`, deux cartes A ≠ B, sur les côtés comptés (M28–M30) :
- `n_A` = côtés dont le deck contient A (le `A` de M33) ; `n_AB` = côtés contenant A et B ; `N` = decks du segment.
- **P(B|A)** = `n_AB / n_A` ; intervalle de Wilson (M37) avec `k = n_AB`, `n = n_A`.
- **Lift** = `P(B|A) / P(B)` = `n_AB × N / (n_A × n_B)` ; symétrique ; > 1 : associées plus que le hasard.
- Lecture : P(B|A) répond à « que joue-t-on avec A ? » (dominé par les cartes très jouées) ; le lift répond à « qu'est-ce qui va **spécifiquement** avec A ? » (instable quand `n_B` est petit). On publie les deux ; la liste par défaut est triée par P(B|A), le lift en colonne.
- Variantes fusionnées (M31) : une carte en évolution compte comme la carte.
- Ce n'est **pas** une « synergie » au sens de la performance : deux cartes jouées ensemble ne gagnent pas forcément ensemble. Un écart de winrate de la paire (A avec B contre A sans B) est confondu par l'archétype ; il est reporté (§5, « Plus tard »).

### 2.6 Recommandation d'ensemble

| Concept | Recommandation |
|---|---|
| Deck exact | identité `deck_hash` ; publié seulement au-dessus du seuil §4 ; pas d'unité de signal en v0.3 |
| Archétype | pivot à distance ≤ 2, registre en ajout seul, permanent d'une saison à l'autre (métriques par saison, M35) |
| Variante | deck exact d'un archétype, décrit par sa différence au pivot |
| Constitution | coût moyen, cycle, champions, évolutions / héros, sorts / bâtiments si la convention d'id tient ; carte de victoire seulement si Q41 = oui |
| Type de deck | profil d'élixir (règle fixe sur l'API) ; pas de styles rédigés à la main |
| Co-occurrence | P(B\|A) et lift, sans signal en v0.3a |

### 2.7 Limites à publier (méthode, J30)
1. Un archétype est un regroupement par **proximité de cartes**, pas un style de jeu ; deux archétypes proches (d = 3) peuvent se jouer pareil.
2. Le registre dépend de l'ordre d'apparition des decks : un nouveau pivot peut reprendre des decks rattachés jusque-là à un pivot plus ancien (DK3).
3. Les côtés d'un même joueur ne sont pas indépendants ; c'est plus marqué pour un deck que pour une carte (un joueur, un deck) : d'où le seuil de joueurs distincts (§4).
4. L'écart de winrate d'un archétype mélange la force du deck et celle de ses joueurs (déjà vrai pour les cartes, M44) ; en Top 100, un archétype peut n'être joué que par une poignée de très bons joueurs.

---

## 3. Règles et métriques candidates

### 3.1 Règles

| ID | Règle | Pilier(s) | Définition précise | Valeurs de départ (clé provisoire) |
|----|-------|-----------|--------------------|-------------------------------------|
| DK1 | Côté de deck compté | P2, P3 | Mêmes côtés que M28–M30 (même plafond, mêmes segments emboîtés, même jour M32). Pour chaque côté compté : `deck_hash`, archétype (DK3), adversaire (son deck, son archétype, sa strate dans / hors segment, M33). Aucun nouveau filtre. | — |
| DK2 | Registre des archétypes | P2, P3 | Chaque jour `D` analysé, sur le **segment de référence** Top 1000 et la fenêtre `[D − 6, D]` : candidats = decks exacts avec `A ≥ ARCH_PIVOT_MIN_SIDES` et `joueurs ≥ ARCH_PIVOT_MIN_PLAYERS`, triés par `A` décroissant puis `deck_hash` croissant. Un candidat à `d ≤ ARCH_MAX_DISTANCE` d'un pivot existant (ou d'un pivot créé plus tôt dans la même passe) est ignoré ; sinon il devient pivot : `archetype_id = deck_hash`, `created_on = D`. **Ajout seul** : un pivot n'est jamais supprimé ni déplacé (un archétype délaissé a un usage nul). Le registre est un produit de `analyze`, rejouable en traitant les jours dans l'ordre. | `ARCH_MAX_DISTANCE = 2` [CAL] ; `ARCH_PIVOT_MIN_SIDES = 50` [CAL] ; `ARCH_PIVOT_MIN_PLAYERS = 5` (≥ seuil §4) |
| DK3 | Rattachement d'un deck | P2 | Un deck (côté compté ou adversaire) est rattaché au pivot de plus petite distance parmi ceux à `d ≤ ARCH_MAX_DISTANCE` ; à égalité, le plus ancien (`created_on`), puis le plus petit `archetype_id`. Aucun pivot à portée → « hors archétype ». **Cohérence des fenêtres** : les deux fenêtres d'un delta ou d'un signal d'archétype sont calculées avec **le même registre** (celui du jour `D`), sur les combats encore en base ; les lignes quotidiennes déjà figées (M41) gardent le registre de leur calcul. | — |
| DK4 | Noyau et cartes flexibles | P2 | Pour un archétype, un segment, une fenêtre : part de chaque carte = côtés de l'archétype qui la contiennent / côtés de l'archétype. **Noyau** : part ≥ `ARCH_CORE_MIN_SHARE` ; **flexible** : entre `ARCH_FLEX_MIN_SHARE` et le noyau. | `ARCH_CORE_MIN_SHARE = 0.90` ; `ARCH_FLEX_MIN_SHARE = 0.20` |
| DK5 | Nom d'un archétype | P2 | Généré par règle fixe, noms de cartes de l'API : (1) carte(s) de victoire du pivot si `ARCH_WIN_CONDITION_IDS` existe (Q41), par coût décroissant puis id ; (2) complété jusqu'à `ARCH_NAME_CARDS` cartes par les cartes du noyau de plus fort lift dans le Top 1000, saison en cours, puis id. Séparateur « · ». Le nom est figé à la création du pivot (stabilité des liens) ; l'identifiant reste le hash. | `ARCH_NAME_CARDS = 3` |
| DK6 | Variante | P2, P3 | Deck exact d'un archétype ; `diff` = (cartes du pivot absentes, cartes ajoutées), triées par id, publiées par `analyze`. Une variante sous le seuil de publication (§4) n'est pas listée : elle entre dans « autres variantes » (nombre de decks et côtés seulement). | — |
| DK7 | Constitution | P2 | Grandeurs du §2.4, par deck exact ; par archétype = moyenne pondérée par les côtés. **Tranches** pour J28 : coût moyen `[<3,0 ; 3,0–3,5 ; 3,5–4,0 ; 4,0–4,5 ; ≥4,5]`, sorts `0, 1, 2, 3+`, bâtiments `0, 1, 2+`. Par tranche : usage, winrate et écart (DK8). | `DECK_ELIXIR_BINS = [3.0, 3.5, 4.0, 4.5]` [CAL] |
| DK8 | Métriques d'un archétype, d'un deck, d'une tranche | P2, P3 | Pour une entité `E` (archétype, deck exact ou tranche), `S`, `w` (rapport des sommes, M35) : `A_E` côtés ; `usage = A_E / decks` ; `players` = joueurs distincts ayant au moins un côté compté dans `E` sur la fenêtre ; `top_player_share` = côtés du joueur le plus présent / `A_E` (publié comme part seulement). **Miroir** : adversaire dans la même entité (même archétype ; même deck exact ; même tranche) ; compté dans l'usage, exclu du winrate, comme M34. `wins`, `losses`, `draws`, `wins_opp_out`, `losses_opp_out` sur les côtés non miroirs ; `winrate`, `wr_rel` et `ref_c` **exactement selon M43–M44** (mêmes références du segment, même repli). Intervalles M37. Deltas M36. **Fenêtres** : 3, 7, 14, saison (pas de fenêtre d'un jour, §4). | `DECK_WINDOWS_DAYS = [3, 7, 14]` + `season` |
| DK9 | ARCH_RISING / ARCH_FALLING | P3 | M39 appliqué à l'usage d'un archétype, mêmes conditions (0) à (6) et mêmes clés de seuil, **plus** : (7) `players ≥ ARCH_SIGNAL_MIN_PLAYERS` dans la fenêtre courante (et dans la précédente pour FALLING) ; (8) `top_player_share ≤ ARCH_SIGNAL_MAX_PLAYER_SHARE` dans la fenêtre portée par le signal (courante pour RISING, précédente pour FALLING). Règle d'affichage 7 j / 3 j et « contradictoires » de M39 ; `top100_lead` identique. « Hors archétype » n'a jamais de signal. Nombre de tests : archétypes × 3 segments × 2 fenêtres × 2 sens [À MESURER : nombre d'archétypes actifs] ; à `z ≥ 3`, faux positifs attendus ≈ 0,13 % des tests avant les filtres (5) à (8). | `ARCH_SIGNAL_MIN_PLAYERS = 10` [CAL] ; `ARCH_SIGNAL_MAX_PLAYER_SHARE = 0.25` [CAL] ; clés de M39 |
| DK10 | NEW_DECK_EMERGING et VARIANT_SHIFT | P3 | **NEW_DECK_EMERGING** : un ARCH_RISING (DK9) de fenêtre 7 j dont l'archétype a `created_on ≥ D − ARCH_NEW_MAX_AGE_DAYS` **ou** `U0 < ARCH_NEW_PRIOR_MAX_USAGE` ; c'est une **étiquette** posée sur un signal déjà validé, pas un test de plus (pas de faux positifs ajoutés). **VARIANT_SHIFT** : pour une variante `v` d'un archétype `X` : part `s = A_v / A_X` ; test M39 sur `s` (`N` = côtés de `X` dans chaque fenêtre, `w = 7`), avec `A_X ≥ SIGNAL_MIN_DECKS / 5` dans chaque fenêtre, `|s1 − s0| ≥ VARIANT_MIN_ABS_DELTA`, `z ≥ SIGNAL_Z_MIN`, et `v` publiable (§4) dans la fenêtre courante. | `ARCH_NEW_MAX_AGE_DAYS = 14` ; `ARCH_NEW_PRIOR_MAX_USAGE = 0.002` [CAL] ; `VARIANT_MIN_ABS_DELTA = 0.10` [CAL] |
| DK11 | PAIR_SHIFT (co-occurrence, **non recommandé avant mesure**) | P3 | Test M39 sur P(B\|A) (`N` = `n_A` de chaque fenêtre, `k = n_AB`) avec `z ≥ PAIR_SIGNAL_Z_MIN`, `n_A ≥ SIGNAL_MIN_DECKS` dans chaque fenêtre, `n_AB0 + n_AB1 ≥ SIGNAL_MIN_APPEARANCES`, `|Δ| ≥ PAIR_MIN_ABS_DELTA`, **et** variation du lift `|Δlift| ≥ PAIR_MIN_LIFT_DELTA` (sinon la hausse de P(B\|A) n'est que celle de B, déjà portée par le signal de carte). **Pourquoi pas tout de suite** : ≈ 125 × 124 paires ordonnées × 3 segments × 2 fenêtres × 2 sens ≈ 186 000 tests par jour ; à `z ≥ 3`, ≈ 250 faux signaux par jour sous l'hypothèse nulle ; à `z ≥ 4` (p ≈ 3·10⁻⁵), ≈ 6 avant filtres. Seuil fort obligatoire et mesure du taux sur 14 jours avant toute publication. | `PAIR_SIGNAL_Z_MIN = 4.0` [CAL] ; `PAIR_MIN_ABS_DELTA = 0.05` [CAL] ; `PAIR_MIN_LIFT_DELTA = 0.20` [CAL] |
| DK12 | Seuils de publication et d'affichage | P3, vie privée | Voir §4 (règle unique, appliquée par `analyze` **avant** l'écriture du snapshot). | §4 |

### 3.2 Ordres de grandeur (plafonds, pas mesures)
Plafond M30 : ≤ 1 000 decks par jour en Top 100, ≤ 5 000 en Top 500, ≤ 10 000 en Top 1000 (volumes réels [À MESURER]).

| Question | Calcul (plafond) | Conséquence |
|---|---|---|
| Usage minimal d'un archétype pour un winrate affichable (`games ≥ WINRATE_MIN_GAMES = 100`) sur 7 j | Top 100 : 100 / 7 000 ≈ **1,4 %** ; Top 1000 : 100 / 70 000 ≈ **0,14 %** (avant miroirs et égalités) | en Top 100, seuls les archétypes majeurs auront un écart ; c'est normal et voulu (P3) |
| Combien de joueurs pour `SIGNAL_MIN_APPEARANCES = 100` ? | 10 côtés par jour et par joueur → **2 joueurs** suffisent sur 7 j | d'où DK9 (7) et (8) : sans seuil de joueurs, deux joueurs font un « méta qui monte » |
| Co-occurrence d'une carte à 10 % d'usage, Top 1000, 7 j | `n_A` ≈ 7 000 ; P(B\|A) = 30 % → demi-largeur de Wilson ≈ 1,1 pt | la co-occurrence des cartes fréquentes est **précise** dès v0.3a |
| Même carte en Top 100 | `n_A` ≈ 700 → ≈ 3,4 pt | publiable avec `PAIR_MIN_N_A = 200` |
| Decks exacts publiables | [À MESURER] nombre de decks avec ≥ 5 joueurs et ≥ 30 côtés sur 7 j, part des côtés couverts | décide si les pages deck (v0.4) valent le coût |
| Archétypes | [À MESURER] nombre de pivots et couverture à D = 1, 2, 3 ; renouvellement du registre par semaine | décide `ARCH_MAX_DISTANCE` et la viabilité de v0.3b |

Stockage et taille du snapshot (paires : jusqu'à ≈ 7 750 paires non ordonnées × 3 segments par jour) : **au game-architect** (Q49). Contrainte de design : `card_daily_stats` n'est jamais purgée (D31) ; une table quotidienne de paires du même régime pèserait bien plus [À MESURER].

---

## 4. Garde-fous

### 4.1 Seuil de publication (vie privée et P3)
**Règle (DK12).** Une entité « deck » — deck exact, variante, archétype — n'apparaît **nulle part** dans les données publiées (snapshot du dépôt public, fichiers du site, rapport de Claude) pour un segment et une fenêtre, sauf si **les deux** conditions sont tenues sur cette fenêtre :
- `players ≥ DECK_PUBLISH_MIN_PLAYERS` (joueurs distincts) ;
- `A_E ≥ DECK_PUBLISH_MIN_SIDES`.

Sinon, elle est fondue dans un agrégat (« autres variantes », « hors archétype », « autres decks ») dont seuls le **nombre d'entités** et les **côtés** sont publiés. Valeurs de départ : `DECK_PUBLISH_MIN_PLAYERS = 5`, `DECK_PUBLISH_MIN_SIDES = 30` [CAL ; le 5 est un choix de prudence, Q43].

Compléments :
- **Pas de fenêtre d'un jour** pour les decks (DK8) : en Top 100, un jour ≈ 100 joueurs, chaque deck rare y est un joueur.
- La règle s'applique **par segment** : un archétype publiable en Top 1000 peut ne pas l'être en Top 100 ; il y apparaît alors comme « volume insuffisant », sans chiffre.
- `players` et `top_player_share` sont des **comptes** calculés à partir des tags dans `analyze` ; aucun tag, nom ou rang ne sort de la base (comme aujourd'hui).
- **Paires** (co-occurrence) : publiées si `n_A ≥ PAIR_MIN_N_A` et `n_AB ≥ PAIR_MIN_N_AB` ; une paire est une statistique sur beaucoup de decks, le seuil de joueurs n'est donc exigé que pour `n_AB` petit : `players_AB ≥ DECK_PUBLISH_MIN_PLAYERS`. `PAIR_MIN_N_A = 200`, `PAIR_MIN_N_AB = 30` [CAL].
- Le **pivot** d'un archétype est publiable par construction (`ARCH_PIVOT_MIN_PLAYERS ≥ DECK_PUBLISH_MIN_PLAYERS`, vérifié par test de config). Si un pivot passe sous le seuil dans un segment, sa liste de cartes reste publiable (elle l'a été à la création) mais pas ses chiffres de ce segment.
- **Archive de saison (v0.2.1)** : même règle avant export.

### 4.2 P3 — pas de signal sous le seuil
- Tous les signaux de deck héritent des seuils de M39 (volume, apparitions, z, delta absolu et relatif) **et** ajoutent les seuils de joueurs (DK9 (7), (8)).
- Une entité non publiable ne porte **jamais** de signal (§4.1 prime).
- Affichage : usage sous `USAGE_MIN_DECKS` (sur les decks du segment) ou entité sous seuil → « volume insuffisant (n = …) » ; winrate et écart sous `WINRATE_MIN_GAMES` → « — » avec `n` ; « faible confiance » entre 100 et 400 parties (M38, mêmes clés).
- Calculabilité : un équivalent de M46 pour les signaux d'archétype (registre trop jeune, fenêtres incomplètes) ; « pas encore calculable » distinct de « rien au-dessus des seuils ».

### 4.3 M38 — pas de couleur de tendance hors signaux
- Deltas d'usage d'archétype, deltas de P(B|A), écarts de winrate, différences de constitution entre tranches : nombres signés, **sans couleur, sans flèche, sans mot « monte » ou « chute »**.
- Seuls ARCH_RISING, ARCH_FALLING, NEW_DECK_EMERGING, VARIANT_SHIFT (et PAIR_SHIFT s'il est validé) portent flèches et couleurs, selon les mêmes règles que M39–M40 (échantillon à une interaction au plus, sur place).
- Un lift > 1 n'est pas une « force » : pas de couleur sur le lift.
- Sur J28 (constitution) : aucun classement « gagnant / perdant » coloré ; l'écart par tranche suit M38 comme un écart de carte.

---

## 5. Découpe proposée

Prérequis communs : jalon v0.2 livré (snapshots, signaux de cartes) ; mesures L82 rendues ; **≥ 14 jours de données** propres (critère de sortie v0.3 de la roadmap). Avec une collecte valide depuis le 16/11/2026, 14 jours sont atteints le 29/11 ; le reset du 07/12/2026 remet les fenêtres à zéro (M35) : la calibration doit se faire sur la saison de novembre ou attendre le 21/12 [dates indicatives, selon la validité réelle des jours].

| Étape | Contenu | Besoins | Critère de sortie (vérifiable par le QA) | À décider par l'humain |
|---|---|---|---|---|
| **v0.3-0 Mesure et cadrage** (sans site) | L82 ; vérification de la convention d'id (type de carte) et des cartes sans `elixirCost` ; simulation du registre DK2 à D = 1, 2, 3 sur les données réelles ; volume des paires | — | rapport chiffré : couverture des archétypes, nombre de pivots, renouvellement par semaine, part des decks exacts publiables, taille du snapshot et de la base ; seuils `[CAL]` proposés | Q40 (archétype), Q41 (référentiel de victoire), Q43 (seuil de vie privée) |
| **v0.3a Compagnons de carte** | co-occurrence P(B\|A) et lift dans la page d'une carte (par segment, fenêtres 7, 14, saison) ; constitution des decks qui jouent la carte (coût moyen) ; méthode étendue | J18, J30 (partiel) | pour 3 paires × 3 segments × 1 fenêtre tirées au hasard, une requête du QA indépendante du code retrouve `n_A`, `n_AB`, `N` ; une paire sous `PAIR_MIN_N_AB` n'apparaît dans aucun fichier publié ; aucune couleur ni flèche sur les deltas de paires ; snapshot ≤ budget fixé par l'architecte | Q46 (pas de signal de paire maintenant) |
| **v0.3b Archétypes** | registre DK2–DK5, métriques DK8, ARCH_RISING / FALLING (DK9) ; liste des archétypes par segment ; page d'un archétype (noyau, flexibles, variantes publiables, constitution, historique) ; dans la page d'une carte : archétypes qui la jouent ; agrégats de constitution par tranche (J28) | J17, J24, J25 (liste), J27, J28 | **rejeu** : deux exécutions sur les mêmes combats donnent le même registre et les mêmes lignes ; tests de DK3 (égalité de distance, plus ancien gagne) ; invariants : Σ côtés des archétypes + hors archétype = `decks` par segment et jour ; aucune entité sous le seuil §4 dans les fichiers publiés (test sur fixture avec un deck joué par 4 joueurs) ; faux signaux mesurés sur ≥ 14 jours ; l'humain relit 10 archétypes tirés au hasard et juge le regroupement acceptable | validation des regroupements sur exemples ; noms générés acceptés (Q44) |
| **v0.3c Émergence et alertes** | NEW_DECK_EMERGING, VARIANT_SHIFT (DK10) ; alertes Discord (J19) pour les signaux de cartes et d'archétypes ; blocs de deck dans le snapshot pour le rapport de Claude (J16) | J26, J19 | sur ≥ 14 jours, nombre moyen de NEW_DECK_EMERGING et VARIANT_SHIFT par jour ≤ seuil fixé par l'humain ; chaque signal publié porte `n`, joueurs, `top100_lead` ; chaque chiffre de deck cité par le rapport se retrouve dans le snapshot | volume d'alertes acceptable ; PAIR_SHIFT : oui / non après mesure |
| **v0.4 Pages deck et lecture** | page d'un deck exact publiable (8 cartes, constitution, variantes voisines, historique) ; lien de copie si accepté ; affichage du rapport ; lecture de J28 | J25 (page), J29, J16 | aucun deck sous le seuil n'a de page (le lien est absent, l'URL directe donne « deck non publié ») ; adresses stables (`/decks/{deck_hash}`, `/archetypes/{archetype_id}`, forme à confirmer par le ui-designer) | Q45 (lien vers le jeu), Q47 (pages deck exact ou non) |
| **Plus tard** | affrontements archétype × archétype (J31) ; écart de winrate d'une paire ou d'une carte **dans** son archétype (réponse à la limite M44 « archétypes ») ; styles de jeu par rôles | J31 | — | Q48 |

**Impact attendu sur le site actuel (pour le ui-designer, sans préjuger des écrans)** : la page d'une carte (S3) gagne deux blocs (compagnons en v0.3a, archétypes en v0.3b) ; l'accueil (S1, variante C, D96) pourrait accueillir les signaux d'archétype comme une ligne de plus par couple entité-type, à mesurer contre la charge réduite obtenue par D95–D96 ; la méthode (S4) s'étend (J30) ; deux familles de pages nouvelles (archétypes en v0.3b, decks en v0.4).

---

## 6. Questions (numérotation partagée)

| N° | Question | Hypothèse de travail |
|----|----------|----------------------|
| **Q40** | Définition de l'archétype : pivot à distance ≤ 2 (recommandé), carte de victoire + noyau, ou règles de style ? Registre permanent d'une saison à l'autre ? | pivot, D = 2 à confirmer par L82 ; registre permanent, métriques par saison |
| **Q41** | Accepte-t-on un **référentiel tenu à la main** des cartes de victoire (`ARCH_WIN_CONDITION_IDS`, ≈ 25–35 ids dans la config, mis à jour à chaque nouvelle carte), pour nommer et filtrer les archétypes ? Il n'entre dans aucun calcul d'appartenance. | oui, limité au nom et au filtre ; carte nouvelle absente = « non classée », jamais bloquant |
| **Q42** | Vocabulaire : « variante » réservé aux decks, « évolution / héros » pour les cartes (les textes existants qui disent « variantes » pour M14/M31 changent) ? | oui |
| **Q43** | Seuil de vie privée : 5 joueurs distincts et 30 côtés par segment et fenêtre, pas de fenêtre d'un jour pour les decks. Plus strict (10 joueurs) ? | 5 et 30, à revoir avec la mesure de la part des côtés publiables |
| **Q44** | Noms d'archétypes générés par règle (cartes de victoire puis cartes du noyau par lift), figés à la création, plutôt que des noms d'usage de la communauté écrits à la main ? | générés |
| **Q45** | Lien « copier le deck » vers le jeu : il ouvre une adresse de Supercell (aucune ressource chargée, mais un deuxième domaine tiers en lien sortant). Accepté ? | à trancher avec la règle « Tiers » du site ; proposé pour v0.4 seulement |
| **Q46** | Signaux de co-occurrence (PAIR_SHIFT) : reportés après mesure du taux de faux positifs sur 14 jours (≈ 186 000 tests par jour) ? | oui, v0.3a sans signal de paire |
| **Q47** | Pages de deck exact en v0.4, ou seulement des pages d'archétype avec la liste des variantes ? | décider sur la part des côtés couverts par les decks publiables [À MESURER] |
| **Q48** | Affrontements archétype × archétype (J31) : hors v0.3 et v0.4 ? | oui, plus tard |
| **Q49** | (game-architect) Stockage des paires et des archétypes : table quotidienne non purgée, ou calcul depuis `battles` dans la fenêtre de conservation avec export à l'archive de saison ? Budget du snapshot ? | à trancher par L82 sur mesure ; la spec n'exige que les fenêtres 3, 7, 14 et saison |
| **Q50** | Calibration : sur la saison de novembre (≥ 14 jours avant le reset du 07/12) ou attendre 14 jours de la saison de décembre ? | novembre si les jours sont valides, revue au 21/12 |
