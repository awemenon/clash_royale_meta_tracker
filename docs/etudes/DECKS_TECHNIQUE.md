# Étude technique — exploitation des decks (v0.3 « Decks et synergies », v0.4 « Lecture »)

> Lot L82, décision D97. Auteur : game-architect. Date : 2026-11-18.
> **Étude sans engagement.** Elle ne modifie ni la spec (`docs/GDD.md`), ni l'architecture
> (`docs/ARCHITECTURE.md`), ni le code. Elle fournit des **faits mesurés** au volet « besoins et
> métriques » du game-designer (L81, `docs/etudes/DECKS.md`) et au ui-designer.
> Les écarts éventuels avec la spec sont listés en §10, pour décision du directeur.

## 0. En bref

- **Le méta est peu diversifié et très concentré.** Sur un jour, le Top 1000 donne ≈ 10 000 côtés
  comptés, mais seulement **≈ 700 decks distincts**, soit 1,4 deck par joueur et par jour. Les 10 decks
  les plus joués font 22 % des côtés et les 100 premiers en font 62 %.
- **Un deck, c'est d'abord un joueur.** En Top 100, on compte 93 à 97 decks distincts pour ≈ 104
  joueurs, et seuls **3 à 5 decks sont joués par au moins 5 joueurs** dans la journée. Le seuil de
  publication doit donc porter sur le **nombre de joueurs distincts**, pas seulement sur le nombre
  d'apparitions (§2.7).
- **Les volumes ne permettent un winrate par deck qu'en Top 1000 et Top 500, sur 7 jours ou plus.**
  À 7 jours, on estime ≈ 115–130 decks à 100 parties ou plus en Top 1000, ≈ 31–33 à 400 parties ou
  plus, et **0** à 400 parties en Top 100.
- **Les archétypes doublent la matière exploitable.** Si l'on regroupe les decks qui diffèrent d'au
  plus 2 cartes, 63 groupes couvrent 74 % des côtés du Top 1000 en un jour, et 12 d'entre eux
  atteignent 400 apparitions sur deux jours.
- **La co-occurrence est le volet le plus robuste.** En Top 1000, ≈ 780 paires de cartes ont 100
  apparitions ou plus **en un seul jour**.
- **Le stockage n'est pas un obstacle si l'on ne stocke que les decks.** Une table `deck_daily_stats`
  compterait ≈ 1 150 lignes par jour, soit ≈ 9–10 Mo au pic (≈ 2 points de quota). Les paires, les
  archétypes et la constitution se **dérivent** de cette table : ils n'ont pas besoin de table propre
  (§4).
- **Anomalie trouvée en passant (§3)** : l'API marque les héros par `evolutionLevel = 2`, mais le code
  actuel les range en « évolution ». Résultat : `hero_appearances` vaut toujours 0 dans les agrégats
  de cartes du site v1.

## 1. Données et méthode

### 1.1 Échantillon (données réelles, téléchargées le 2026-11-18)

| Source | Contenu | Jour mesuré | Combats uniques ce jour-là |
|---|---|---|---|
| Release `j0-probe`, 30 archives `raw-20261114T081518Z` → `raw-20261115T131717Z` (455 Mo) | battlelogs complets (30 entrées) des 1 000 joueurs, **toutes les heures** | **2026-11-14** (jour UTC complet ; les combats de 00:00 à 08:15 viennent des logs de 08:15) | 20 281 (20 348 avec les archives du MVP) |
| Release `archive-2026-11`, 12 archives `run-1` → `run-12` (21 Mo) | archives M16 du MVP (combats nouveaux, manifestes, classements), toutes les 2 h à partir du 2026-11-17 10:45 | **2026-11-17** (avant 10:45, on ne voit que les combats encore dans le log au premier passage) | 19 353 |

Les deux jours appartiennent à la saison `2026-11`. Ils sont espacés de 3 jours : leur union sert à
mesurer la croissance du nombre de decks distincts d'un jour à l'autre. Le 2026-11-17 est un jour
partiel par construction (le premier passage du MVP a lieu à 10:45), mais son volume est très proche
de celui du 14. Le plafond M30 garde les 10 combats **les plus récents** de chaque joueur, et ceux-ci
sont bien couverts.

Les archives ont été téléchargées par l'API REST GitHub (aucun jeton Clash Royale), dans un dossier
du scratchpad réservé aux données non fiables, et lues uniquement avec `python -I`. Elles **ne sont pas
commitées**.

### 1.2 Chaîne reproduite (script autonome)

`docs/etudes/scripts/measure_decks.py` reproduit la chaîne de la spec, avec la seule bibliothèque
standard et sans importer `tracker/` :

- M7 : seuls les combats `pathOfLegend` en 1 contre 1, avec 8 cartes de chaque côté, sont retenus ;
- M11 (approché) : deux observations sont le même combat si elles ont la même paire de tags et un
  `battleTime` à ±2 s ;
- M10/M15 : le rang est celui du classement du passage qui voit le combat en premier ; s'il manque,
  il est rempli plus tard ;
- M28–M30 : un côté est compté si son rang est ≤ 1 000, dans la limite de 10 combats par joueur et
  par jour UTC ; les segments sont emboîtés ;
- M13 : le `deck_hash` est calculé à l'identique ;
- M34 : miroirs et égalités sont exclus des « parties » qui servent au winrate.

Les tags ne servent qu'à appliquer le plafond et à compter les joueurs distincts par deck. Le JSON de
sortie ne contient aucun tag ni aucun nom.

```bash
# J0 (jour complet 2026-11-14) + MVP (2026-11-17) + union des deux jours, ≈ 3 min
python -I docs/etudes/scripts/measure_decks.py --days 2026-11-14,2026-11-17 \
    --out mesures.json --catalog cartes.json DOSSIER_J0 DOSSIER_MVP
python -I docs/etudes/scripts/summarize.py mesures.json      # tableaux de §2
```

On télécharge les archives par l'API REST : `GET /repos/{owner}/{repo}/releases/tags/archive-2026-11`,
puis `GET .../releases/assets/{id}` avec `Accept: application/octet-stream`.

## 2. Mesures

Sauf mention contraire, « app. » désigne les apparitions, c'est-à-dire les côtés comptés (M28) d'un
deck sur la période.

### 2.1 Diversité et concentration, sur 1 jour

| Jour | Segment | côtés comptés | joueurs | decks distincts | decks/joueur/jour | part top 10 | top 50 | top 100 | decks à 1 apparition |
|---|---|---|---|---|---|---|---|---|---|
| 14/11 | Top 100 | 760 | 103 | 93 | 1,34 | 35,9 % | 88,2 % | 100 % | 21 |
| 14/11 | Top 500 | 3 862 | 517 | 355 | 1,31 | 27,0 % | 56,8 % | 70,5 % | 77 |
| 14/11 | Top 1000 | 10 557 | 1 236 | 744 | 1,41 | 22,9 % | 50,6 % | 62,6 % | 149 |
| 17/11 | Top 100 | 781 | 105 | 97 | 1,45 | 41,2 % | 88,0 % | 100 % | 20 |
| 17/11 | Top 500 | 4 022 | 507 | 332 | 1,33 | 26,2 % | 57,1 % | 71,4 % | 53 |
| 17/11 | Top 1000 | 9 581 | 1 107 | 690 | 1,38 | 22,0 % | 49,9 % | 62,5 % | 119 |

La colonne « joueurs » dépasse la taille du segment, car le rang stocké varie d'un passage à l'autre
au cours de la journée. Le deck le plus joué fait 3,7 % du Top 1000 et 4,6 à 6,2 % du Top 100. La
part des miroirs est de 0,7 à 1,8 %, celle des égalités ≈ 0,01 %.

### 2.2 Decks au-dessus des seuils, sur 1 jour (lien avec M38)

| Jour | Segment | ≥ 10 app. | ≥ 20 | ≥ 50 | ≥ 100 | ≥ 200 | ≥ 400 | part des côtés dans les decks ≥ 50 | ≥ 100 parties (`WINRATE_MIN_GAMES`) | ≥ 400 parties (`WINRATE_CONFIDENT_GAMES`) |
|---|---|---|---|---|---|---|---|---|---|---|
| 14/11 | Top 100 | 34 | 10 | 0 | 0 | 0 | 0 | 0 % | 0 | 0 |
| 14/11 | Top 500 | 149 | 38 | 14 | 4 | 0 | 0 | 33 % | 4 | 0 |
| 14/11 | Top 1000 | 342 | 101 | 34 | 20 | 7 | 0 | 44 % | 20 | 0 |
| 17/11 | Top 100 | 33 | 7 | 0 | 0 | 0 | 0 | 0 % | 0 | 0 |
| 17/11 | Top 500 | 152 | 45 | 12 | 5 | 0 | 0 | 29 % | 5 | 0 |
| 17/11 | Top 1000 | 315 | 96 | 38 | 16 | 5 | 0 | 44 % | 16 | 0 |

**À propos de `USAGE_MIN_DECKS = 200`.** Dans M38, ce seuil porte sur le **dénominateur** (Σdecks du
segment sur la fenêtre), et non sur les apparitions de l'objet mesuré. Il est toujours atteint, même
en Top 100 sur un jour (760 decks). Pour les decks, il faudra un **seuil propre**, défini sur les
apparitions du deck ou sur ses joueurs distincts (§2.7). `WINRATE_MIN_GAMES` et
`WINRATE_CONFIDENT_GAMES` s'appliquent tels quels : les parties d'un deck valent ≈ 99 % de ses
apparitions (miroirs et égalités sont rares).

Le palier entre 10 et 14 apparitions est marqué : 342 decks ont 10 apparitions ou plus en Top 1000,
mais seulement 127 en ont 14 ou plus. Il s'explique par le plafond de 10 combats par jour : un deck
joué par **un seul joueur actif** plafonne à 10 apparitions.

### 2.3 Extrapolation à 7 jours et à une saison

**Decks au-dessus d'un seuil.** On fait l'hypothèse de stationnarité suivante : un deck qui atteint
X apparitions sur 7 jours en a ≈ X/7 par jour. On l'a vérifiée sur l'union de deux jours pour les
decks fréquents. Avec deux jours, on prévoit 34 à 38 decks à 100 apparitions ou plus en Top 1000, et
on en mesure 36. Pour 200 apparitions, la prévision est de 16 à 20 et la mesure de 18 ; pour 400, la
prévision est de 5 à 7 et la mesure de 5. L'hypothèse **surestime la traîne** : pour 20 apparitions,
on prévoit 315 à 342 decks et on en mesure 206, parce que les decks peu joués ne reviennent pas
d'un jour à l'autre.

| Segment | 7 j : decks ≥ 100 app. | 7 j : ≥ 200 | 7 j : ≥ 400 | Saison (35 j) : ≥ 400, borne haute |
|---|---|---|---|---|
| Top 100 | ≈ 13–15 | ≈ 4–6 | **0** | ≈ 15–27 |
| Top 500 | ≈ 52–61 | ≈ 26–30 | ≈ 10–12 | ≈ 60–120 |
| Top 1000 | ≈ 115–127 | ≈ 61–66 | ≈ 31–33 | ≈ 130–270 |

**Decks distincts.** D'un jour à l'autre, 66 à 78 % des côtés du second jour utilisent un deck déjà
vu le premier jour (Top 100 → Top 1000), et 91 des 96 decks fréquents (20 apparitions ou plus) du 17
étaient déjà joués le 14. Sur l'union des deux jours, on compte 1 138 decks distincts en Top 1000
pour 744 en un jour. On ajuste une loi de puissance `D(t) = D(1)·t^β` et on donne aussi une borne
linéaire (même nombre de nouveaux decks chaque jour). Les deux jours mesurés étant espacés de 3 jours,
la croissance est un peu surestimée pour des jours consécutifs.

| Segment | 1 j | 2 j (mesuré) | β | 7 j (puissance / linéaire) | saison 35 j (puissance / linéaire) |
|---|---|---|---|---|---|
| Top 100 | 93 | 154 | 0,73 | ≈ 380 / 460 | ≈ 1 240 / 2 170 |
| Top 500 | 355 | 552 | 0,64 | ≈ 1 230 / 1 540 | ≈ 3 400 / 7 050 |
| Top 1000 | 744 | 1 138 | 0,61 | ≈ 2 450 / 3 110 | **≈ 6 600 / 14 100** |

La croissance vient surtout de la rotation des joueurs : 1 684 joueurs distincts sur les deux jours,
contre ≈ 1 200 par jour. Elle ne vient pas d'un renouvellement du méta.

### 2.4 Distance entre decks, variantes et archétypes

La distance entre deux decks est le nombre de cartes qui diffèrent (de 0 à 8). Pour chaque deck
fréquent, on compte les decks distincts situés à 1 carte et à 2 cartes.

| Période | Segment | decks fréquents | médiane à 1 carte (max) | médiane à 2 cartes (max) | app. des voisins à 1 carte / app. du deck (médiane) |
|---|---|---|---|---|---|
| 14/11 | Top 1000, ≥ 50 app. | 34 | 2 (11) | 3 (13) | 0,27 |
| 17/11 | Top 1000, ≥ 50 app. | 38 | 3 (8) | 3 (10) | 0,31 |
| 14+17 | Top 1000, ≥ 50 app. | 68 | 3 (13) | 4 (18) | 0,31 |
| 14/11 | Top 500, ≥ 50 app. | 14 | 2 (3) | 3 (6) | 0,19 |
| 14/11 | Top 100, ≥ 20 app. | 10 | 1 (2) | 1 (2) | 0,07 |

Pour voir ce que donnerait une notion d'archétype, on a testé un **regroupement glouton**. Les decks
sont pris par fréquence décroissante. Un deck situé à ≤ d cartes d'une ancre existante la rejoint
(l'ancre la plus fréquente). Sinon, il devient lui-même une ancre s'il a au moins 20 apparitions.
Les autres decks ne sont pas classés.

| Période | Segment | archétypes (ancre ≥ 20, d ≤ 2) | part des côtés couverte | ≥ 100 app. | ≥ 200 | ≥ 400 | variantes par archétype (médiane) |
|---|---|---|---|---|---|---|---|
| 14/11 | Top 100 | 9 | 43 % | 0 | 0 | 0 | 2 |
| 14/11 | Top 500 | 30 | 64 % | 9 | 2 | 0 | 4 |
| 14/11 | Top 1000 | 63 | 75 % | 27 | 13 | 3 | 4 |
| 17/11 | Top 1000 | 63 | 74 % | 22 | 11 | 2 | 4 |
| 14+17 | Top 100 | 18 | 63 % | 3 | 0 | 0 | — |
| 14+17 | Top 1000 | 129 | 84 % | 40 | 24 | 12 | — |

Avec d ≤ 1, on obtient 74 à 75 archétypes en Top 1000, qui couvrent 68 à 69 % des côtés. Avec une
ancre à 50 apparitions ou plus, on en obtient 28 à 30, qui couvrent 59 à 60 % des côtés. À 7 jours,
on attend par stationnarité **≈ 35–40 archétypes à 400 apparitions ou plus en Top 1000**,
≈ 15–20 en Top 500 et ≈ 0–4 en Top 100. Ce sont des ordres de grandeur, car le regroupement change
avec la fenêtre.

**Constat.** Les variantes existent (2 à 4 decks voisins par deck fréquent), mais elles pèsent peu
par rapport au deck principal. Le regroupement à 2 cartes près fait passer la part du méta
« lisible » de 44 % (decks à 50 apparitions ou plus) à 60–75 %. En revanche, l'algorithme glouton
**n'est pas stable** dans le temps : les ancres et le rattachement des variantes dépendent de la
fenêtre. Un archétype publié aura besoin d'une identité stable (§9, étape 3).

### 2.5 Co-occurrence de cartes

Chaque deck contient 28 paires de cartes. Une paire « exploitable » est une paire qui a assez
d'apparitions pour un usage ou un winrate. La colonne `P(B|A)` compte, dans chaque sens, les couples
(A, B) où A a au moins 200 apparitions et la paire au moins 100.

| Période | Segment | cartes vues | paires vues | paires ≥ 100 | ≥ 200 | ≥ 400 | ≥ 1 000 | `P(B\|A)` exploitables |
|---|---|---|---|---|---|---|---|---|
| 14/11 | Top 100 | 112 | 1 386 | 6 | 0 | 0 | 0 | 9 |
| 14/11 | Top 500 | 121 | 2 943 | 285 | 99 | 9 | 0 | 508 |
| 14/11 | Top 1000 | 121 | 3 985 | 782 | 433 | 141 | 8 | 1 547 |
| 17/11 | Top 1000 | 122 | 3 785 | 731 | 365 | 121 | 8 | 1 446 |
| 14+17 | Top 100 | 117 | 1 807 | 82 | 10 | 0 | 0 | 110 |
| 14+17 | Top 1000 | 122 | 4 497 | 1 191 | 754 | 393 | 87 | 2 379 |

Sur 7 jours, par stationnarité, on attend en Top 1000 ≈ 1 100 paires à 400 apparitions ou plus, et en
Top 100 quelques dizaines (≈ 50). Une paire pèse au plus 7 381 lignes possibles (122 cartes), et
toutes se déduisent des comptes par deck (§4).

### 2.6 Constitution : ce que donne l'API et ce qui manque

**Attributs mesurés dans les battlelogs.** Sur 123 cartes observées, chaque carte porte `id`, `name`,
`rarity`, `elixirCost`, `maxLevel`, `iconUrls` et, quand elle en a, `maxEvolutionLevel`, ainsi que
`level`, `starLevel` et `evolutionLevel` pour le joueur. Ce sont les champs que `tracker.cards` lit
dans `/cards` (ARCHITECTURE §11.3). L'étude n'a pas appelé `/cards` (pas de jeton). La fixture
`tests/fixtures/cards.json` a la même forme et contient en plus `supportItems`.

| Attribut | Disponible | Mesure |
|---|---|---|
| `elixirCost` | oui, sauf pour **Mirror** (coût variable) | 1,2 à 1,8 % des côtés du Top 1000 contiennent Mirror : coût moyen calculé sur 7 cartes |
| `rarity` | oui : common 29, rare 31, epic 33, legendary 22, **champion 8** | 17 % des decks du Top 1000 ont 1 champion, 0,1 % en ont 2 |
| `maxEvolutionLevel` | oui, c'est un **champ de bits** : 1 = évolution seule (40 cartes), 2 = héros seul (13), 3 = évolution et héros (5 : Knight, Giant, Valkyrie, Musketeer, Wizard) | les icônes concordent : `evolutionMedium` sur 45 cartes, `heroMedium` sur 18 |
| `evolutionLevel` (dans le deck joué) | oui : **1 = joué en évolution, 2 = joué en héros**, absent = normal | les cartes « héros seul » n'ont jamais `evolutionLevel = 1` (57 616 observations à 2, 0 à 1) ; 94 % des decks du Top 1000 jouent 2 évolutions ; 78 % jouent 1 héros et 4,5 % en jouent 2 |
| Tour (`supportCards[0]`) | oui, déjà stockée (`tower_x`) | Tower Princess 93 %, Royal Chef 3,6 %, Dagger Duchess 2,5 %, Cannoneer 1,1 % |
| Type troupe / bâtiment / sort | **non**, en tant que champ | il se dérive du **préfixe de l'id** : 26… = troupes (87), 27… = bâtiments (13), 28… = sorts (23). C'est une convention de l'API, non documentée, à vérifier pour chaque nouvelle carte |
| Rôle (win condition, sort léger/lourd, mini-tank, anti-air…) | **non** | à maintenir à la main (≈ 20–25 win conditions sur 123 cartes), ou à dériver partiellement (sort = préfixe 28 ; coût) |
| Nom d'archétype (« Hog 2.6 », « Log Bait »…) | **non** | à dériver (win condition principale + coût moyen) ou à maintenir à la main |

**Constitution des decks** (côtés comptés, coût moyen sur les cartes de coût connu) :

| Segment (14/11) | coût moyen : p10 / médiane / p90 (moyenne) | cycle (4 cartes les moins chères) : p10 / médiane / p90 |
|---|---|---|
| Top 100 | 2,62 / 3,25 / 4,12 (3,38) | 7 / 9 / 12 |
| Top 500 | 2,75 / 3,38 / 4,12 (3,45) | 7 / 9 / 12 |
| Top 1000 | 2,75 / 3,62 / 4,12 (3,51) | 7 / 10 / 13 |

Le 17/11 donne les mêmes valeurs à ±0,05 près. Le coût moyen, le cycle, le nombre de champions, les
évolutions et héros joués et la tour sont **calculables par le code** à partir du deck et de
`catalog.json`, sans saisie manuelle. Seuls les **rôles** et les **noms d'archétypes** demandent une
table maintenue à la main, par exemple `data/cards/roles.json`, versionnée et relue à chaque nouvelle
carte.

### 2.7 Vie privée : joueurs distincts par deck

| Période | Segment | decks distincts | joués par ≥ 2 joueurs | ≥ 5 joueurs | ≥ 10 joueurs | decks ≥ 20 app. joués par 1 seul joueur | decks ≥ 50 app. avec < 5 joueurs |
|---|---|---|---|---|---|---|---|
| 14/11 | Top 100 | 93 | 21 | **3** | 0 | 0 | — |
| 14/11 | Top 1000 | 744 | 184 | 60 | 31 | 0 | 0 |
| 17/11 | Top 100 | 97 | 22 | **5** | 0 | 0 | — |
| 17/11 | Top 1000 | 690 | 149 | 59 | 27 | 0 | 0 |
| 14+17 | Top 100 | 154 | 38 | 9 | 2 | **3** | 0 |
| 14+17 | Top 1000 | 1 138 | 244 | 90 | 44 | **49** | 0 |

- Sur un jour, le plafond M30 (10 combats par joueur) garantit mécaniquement qu'un deck à N
  apparitions a au moins ⌈N/10⌉ joueurs. Sur une fenêtre de w jours, un seul joueur peut produire
  10·w apparitions. C'est ce que montre l'union de deux jours : **49 decks à 20 apparitions ou plus
  y sont joués par un seul joueur** en Top 1000. Un seuil en apparitions ne protège donc pas sur
  7 jours ou sur la saison.
- La part du joueur le plus actif dans un deck fréquent (50 apparitions ou plus) va jusqu'à 20 % sur
  un jour et 40 % sur deux jours.
- En Top 100, une « liste des decks » est presque une liste des decks **de chaque joueur** du
  classement. Croisée avec le classement public, elle permet d'identifier les joueurs, ce qui va
  contre l'anti-objectif « pas de suivi de joueurs individuels ».

**Conséquence technique.** On ne publie un deck (ou une variante) que s'il est joué par au moins
`k` **joueurs distincts** sur la fenêtre affichée. La valeur de `k` revient au game-designer ; 5 est
une base de discussion. On peut le vérifier exactement par `count(distinct tag)` sur `battles` (en
base pendant toute la saison, M27), ou de façon prudente sans tag stocké, avec la règle
`max(joueurs distincts d'un jour) ≥ k` sur la fenêtre. Cette règle garantit au moins `k` joueurs.
Les archétypes et les paires, qui agrègent beaucoup de joueurs, sont moins exposés, mais on leur
applique la même règle.

## 3. Anomalie constatée : héros comptés comme évolutions

`tracker/normalize.py::card_variant` renvoie `VARIANT_EVOLUTION` pour tout `evolutionLevel ≥ 1`, et
M14 dit « héros : champ inconnu [J0] ». Les mesures montrent que `evolutionLevel = 2` désigne un
**héros** (§2.6). Les cartes marquées « héros seul » par `maxEvolutionLevel = 2` (Balloon, Mini
P.E.K.K.A, Mega Minion…) n'apparaissent qu'avec `evolutionLevel = 2` (57 616 observations), jamais
avec 1. Les cartes `maxEvolutionLevel = 3` apparaissent avec 1 (12 340) et avec 2 (19 022).

Effets actuels :

- `variants_a/b` stocke 1 au lieu de 2 pour ≈ 11 % des cartes jouées, soit ≈ 30 % des cartes stockées « en évolution » (MVP, 618 944 cartes observées) ;
- `hero_appearances` vaut toujours 0 dans `card_daily_stats` ;
- `evo_share` inclut les héros (le site v1 affiche des « parts en évolution et en héros », J7).

Les données ne sont pas perdues : le JSON brut est dans les archives M16, et un rejeu les corrige.
Ce point sort du périmètre de l'étude (je ne modifie pas le code). Je le signale au directeur
(§10, E1).

## 4. Stockage : tables possibles et taille

Les tailles sont **calculées** à partir de la disposition physique des lignes Postgres (en-tête 24 o,
pointeur 4 o, alignements, index B-tree de clé primaire à ≈ 90 % de remplissage). Elles n'ont pas
été mesurées sur une base : à vérifier par `pg_total_relation_size` à l'implémentation. Pour
comparaison, la spec estime `card_daily_*` à ≈ 40 Ko par jour pour ≈ 375 lignes, soit ≈ 105 o par
ligne. Ma formule donne 150 o pour la même ligne, elle est donc plutôt pessimiste.

| Table (option) | Lignes par jour (mesuré) | o/ligne (index compris) | Par jour | Au pic (38 j) | Quota au pic | Sans purge, par an |
|---|---|---|---|---|---|---|
| **`deck_daily_stats`** `(season_id, day, segment, deck_hash)` + `card_ids int[8]` + comptes identiques à `card_daily_stats` + `players` (joueurs distincts du jour) | 1 119–1 192 (somme des decks distincts des 3 segments) | ≈ 220 | ≈ 0,25 Mo | **≈ 9,6 Mo** | **≈ +1,9 pt** (pic 322 → ≈ 332 Mo, 66 %) | ≈ 92 Mo (18 pts) : **à purger avec la saison** |
| idem sans `card_ids` + table `decks(deck_hash, card_ids)` | 1 150 + ≈ 400 nouveaux decks par jour (§2.3) | ≈ 165 + ≈ 110 | ≈ 0,23 Mo | ≈ 8,7 Mo | ≈ +1,7 pt | gain marginal, une jointure de plus : **non recommandé** |
| `card_pair_daily_stats` `(season_id, day, segment, card_a, card_b)` + comptes | ≈ 8 300 (1 386 + 2 943 + 3 985) | ≈ 140 | ≈ 1,2 Mo | ≈ 44 Mo | **≈ +9 pts** : pic ≈ 366 Mo, au-dessus du seuil `degraded` de 70 % | **déconseillée** : les paires se **dérivent** exactement de `deck_daily_stats` (28 paires par deck, pondérées par les comptes) |
| `archetype_daily_stats` | ≈ 100 (63 + 30 + 9) | ≈ 150 | 15 Ko | 0,6 Mo | négligeable | inutile si l'archétype se calcule par fenêtre à partir des decks |

**Recommandation.** Une seule table, `deck_daily_stats`, sur le modèle de `card_daily_stats` (M41).
Toutes les autres vues s'en déduisent en Python sur la fenêtre : usage et winrate par deck, variantes
et archétypes, `P(B|A)`, constitution, et même les comptes par carte. Elle est **purgée avec la
saison**, comme `battles` (M27), et non conservée indéfiniment comme `card_daily_*`. Ce qui doit
survivre à la purge passe par l'export de saison v0.2.1 (decks au-dessus du seuil seulement, < 1 Mo
par saison). La marge sous le seuil `degraded` (≈ 28 Mo au pic, GDD §5.2) se réduit d'un tiers : à
arbitrer avec le levier (b) `player_rankings` à 7 jours, qui libère ≈ 30 Mo.

Il n'y a **aucun** coût supplémentaire sur `battles` : les decks y sont déjà, et `deck_hash` est déjà
calculé.

## 5. Coût de calcul (GitHub Actions)

- **Mesuré.** Le script de l'étude lit 21 Mo d'archives du MVP (38 684 combats), applique M7–M30 et
  calcule toutes les mesures de §2 (distances, archétypes, paires, constitution) pour 3 segments en
  **6,8 s** au total (une seule exécution sur la machine de l'étude). Le J0 prend ≈ 3 min, mais
  presque tout ce temps sert à relire 900 000 entrées de battlelogs complets, ce que la production
  ne fait pas.
- **En production**, `tracker.analyze` lit déjà les combats de `D − 2 … D` (≈ 12 Mo par jour d'egress,
  ARCHITECTURE §11.1) pour les cartes. Les decks sont dans les mêmes lignes : **aucune lecture de
  plus**. Les fenêtres de 7 jours, de 14 jours et de la saison se somment sur `deck_daily_stats`
  (≤ 40 000 lignes par saison). Le comptage exact des joueurs distincts par fenêtre se fait **côté
  SQL** (`count(distinct …)` groupé par deck) et ne renvoie que quelques milliers de lignes.
- **Estimation** : quelques secondes de plus par exécution de `site-data.yml`, soit moins d'une
  minute facturée par jour. Le budget `ACTIONS_MINUTES_MONTHLY_BUDGET = 2000` reste inchangé
  (≤ +30 min par mois dans le pire des cas). Le regroupement en archétypes sur une fenêtre de 7 jours
  (≈ 2 500–3 100 decks) se fait en moins d'une seconde avec l'index par sous-ensembles de 6 cartes du
  script.

## 6. Snapshots et site

### 6.1 Taille des snapshots

Le script sérialise un deck × segment × fenêtre en JSON compact (hash, 8 ids, n, w/l/d/m, usage, 3
nombres d'intervalle, 3 d'écart) : **≈ 210 o par entrée**, compressé ≈ 7 fois par gzip. Mesures sur
1 jour, tous segments confondus : 149 entrées à 20 apparitions ou plus (31 Ko, 4 Ko en gzip), 48 à
50 ou plus (10 Ko), 24 à 100 ou plus (5 Ko).

Pour 5 fenêtres (1, 3, 7, 14 jours, saison) × 3 segments avec un seuil de l'ordre de 100
apparitions et 5 joueurs, on estime ≈ 500 à 2 000 entrées, soit **≈ 0,1–0,4 Mo par jour**
(≈ 15–60 Ko en gzip). À cela s'ajoutent les archétypes (≈ 100–300 entrées) et les paires publiables
(≈ 1 000–3 000 entrées à ≈ 60 o, soit ≈ 0,2 Mo).

Total : **≈ 0,3–0,7 Mo par jour en brut**, contre ≈ 250 Ko aujourd'hui pour le snapshot des cartes.
L'historique git grossirait de ≈ 20–50 Mo par an une fois compressé. Pour le limiter, on peut placer
les decks dans un fichier séparé (`data/snapshots/decks-AAAA-MM-JJ.json`, qui laisse intact le schéma
`card_snapshot/1`) et ne garder que le dernier fichier de chaque saison (ARCHITECTURE §11.1 prévoit
déjà cette option).

### 6.2 Pages générables (Astro statique)

- **Mesuré** sur le site actuel (build local avec fixtures) : 52 pages construites en 2,1 s, soit
  ≈ 40 ms par page, et ≈ 52 Ko par page carte. Le `dist/` complet pèse 3,2 Mo.
- **Pages deck.** Si l'on ne génère que les decks publiables (au-dessus du seuil sur la fenêtre de
  7 jours ou sur la saison), on obtient ≈ 150 à 1 000 pages, plus ≈ 40 à 130 pages d'archétype. À
  40 ms par page, cela fait ≈ 10 à 50 s de build et ≈ 10 à 60 Mo de sortie. C'est très loin de la
  limite de build de Vercel Hobby et négligeable face aux 100 Go par mois de bande passante. Une page
  par deck et par segment n'est pas nécessaire : une page deck montre ses trois segments, comme S3
  pour une carte.
- **Identifiant d'URL.** On peut utiliser le `deck_hash` en hexadécimal non signé (16 caractères,
  stable, M13) ou la chaîne canonique `id1-…-id8` (lisible, ≈ 70 caractères). Un deck qui repasse
  sous le seuil perd sa page : il faut alors une redirection, ou une page « volume insuffisant »
  maintenue tant que le deck figure dans la série de la saison.
- **Recherche côté client.** Un index des decks publiés (≈ 1 000 entrées × ≈ 100 o, soit ≈ 100 Ko,
  ≈ 15 Ko en gzip) permet un filtre « decks contenant ces cartes » dans le navigateur. C'est un
  **filtre**, et non un calcul. Il reste donc compatible avec la règle « aucun calcul dans le
  navigateur (tri, filtre et mise en forme seulement) » (§10.7 bis). Il suppose du JavaScript, avec
  un repli sans JS : la liste statique triée.
- **À éviter.** Pas de page pour chaque deck vu (≈ 6 600 à 14 000 par saison, en majorité joués par
  un seul joueur, §2.7). Pas de lecture de Supabase depuis le navigateur pour les decks : l'option A
  de §11.1 de l'architecture n'apporterait rien, puisque tout se pré-calcule.

## 7. Faisabilité par fonctionnalité

| Fonctionnalité | Faisable ? | Conditions mesurées |
|---|---|---|
| Usage par deck (Top 1000, Top 500) | **oui** | dès 1 jour pour ≈ 20 à 40 decks ; seuil de publication en joueurs distincts |
| Usage par deck (Top 100) | **sous conditions** | aucun deck à 50 apparitions ou plus sur 1 jour ; seuls 3 à 5 decks ont 5 joueurs ou plus. Fenêtre ≥ 7 jours, seuil en joueurs distincts, sinon publier par archétype |
| Winrate (et écart M44) par deck | **sous conditions** | Top 1000 : 16 à 20 decks ≥ 100 parties en 1 jour, ≈ 115–127 à 7 jours, ≈ 31–33 ≥ 400 à 7 jours. Top 100 : 0 deck ≥ 400 parties à 7 jours, ≈ 15–27 au mieux sur la saison (borne haute) |
| Variantes (deck à 1–2 cartes d'un deck fréquent) | **oui** | 2 à 4 voisins par deck fréquent ; affichables sur la page du deck principal sous le même seuil de joueurs |
| Archétypes (regroupement automatique) | **sous conditions** | 60 à 75 % du méta couvert. Il faut une identité stable dans le temps (l'algorithme glouton ne l'est pas) et un nom, à maintenir ou dériver d'une table de rôles |
| Co-occurrence `P(B\|A)` et son évolution | **oui** (Top 1000, Top 500) ; **sous conditions** (Top 100, ≥ 7 jours) | 780 paires ≥ 100 par jour en Top 1000 ; à dériver de `deck_daily_stats`, sans table propre |
| Constitution (coût moyen, cycle, champions, évolutions/héros, tour) | **oui** | tout se calcule à partir de `catalog.json` et du deck. Mirror n'a pas de coût (1,2 à 1,8 % des decks). Héros : corriger §3 d'abord |
| Rôles des cartes (win condition, sort…), type d'archétype | **sous conditions** | absents de l'API. Table versionnée maintenue à la main ; le type troupe / bâtiment / sort se dérive du préfixe de l'id |
| NEW_DECK_EMERGING | **sous conditions** | 22 % des côtés d'un jour utilisent un deck absent 3 jours plus tôt, mais ce sont surtout des decks rares. Un signal demande une fenêtre précédente quasi vide **et** un seuil en joueurs distincts. Risque de faux positifs lié à la rotation des joueurs (§2.3) |
| Pages deck et archétype (v0.4) | **oui** | ≈ 150 à 1 000 pages + 40 à 130, build ≈ 10–50 s |
| Recherche « decks avec ces cartes » | **oui** (filtre client) | index ≈ 100 Ko ; repli sans JavaScript |
| Export de saison des decks (v0.2.1) | **oui** | decks au-dessus du seuil : < 1 Mo par saison |

## 8. Risques

| Risque | Gravité | Mesure / parade |
|---|---|---|
| **Ré-identification d'un joueur par son deck** (anti-objectif « pas de suivi de joueurs ») | **haute en Top 100** | 93 à 97 decks pour ≈ 104 joueurs par jour ; 49 decks « fréquents » sur 2 jours sont mono-joueur. Publier sous condition de `k` joueurs distincts sur la fenêtre ; ne jamais publier de rang ni de « deck du n° 1 » ; pas de série jour par jour d'un deck mono-joueur |
| Seuil exprimé en apparitions seulement | haute | inefficace au-delà d'un jour (10·w apparitions possibles pour un seul joueur, §2.7) |
| Archétypes instables d'un jour à l'autre | moyenne | identité attachée à une ancre stable : ancre choisie sur la saison, ou table d'archétypes maintenue à la main et revue chaque saison |
| Quota : table de paires ou conservation sans purge | moyenne | dériver les paires ; purger `deck_daily_stats` avec la saison (+1,9 pt au pic seulement) |
| Bruit du winrate par deck en Top 100 | moyenne | règles M38 inchangées ; le Top 100 passe par les archétypes |
| Héros mal classés (§3) | moyenne | correction de `card_variant` et rejeu avant toute statistique « héros » |
| Fausses émergences dues à la rotation des joueurs | moyenne | seuil en joueurs distincts ; à calibrer sur ≥ 14 jours (critère de v0.3 dans la roadmap) |
| Taille de l'historique git (snapshots de decks) | faible | fichier séparé ; ne garder que le dernier snapshot de chaque saison si besoin |
| Nouvelles cartes : rôle et type inconnus | faible | « non classé » par défaut ; le préfixe d'id donne le type ; une alerte du QA quand une carte du catalogue n'a pas de rôle |

## 9. Découpe technique recommandée

1. **Préalable (hors decks, court).** Corriger la détection des héros (`evolutionLevel = 2`),
   rejouer les archives et documenter `maxEvolutionLevel` comme champ de bits (§3, E1). Sans cela,
   aucune statistique « héros » n'est juste.
2. **Socle de données decks (v0.3-a).** Migration `deck_daily_stats` (mêmes comptes que
   `card_daily_stats` + `card_ids` + `players`), écrite par `tracker.analyze` sur `D − 2 … D`, purgée
   avec la saison. Pas de publication. Mesures du QA pendant ≥ 14 jours : taille réelle par ligne,
   decks distincts par jour et par saison, joueurs par deck. Ces chiffres valident ou corrigent
   §2.3 et §4.
3. **Statistiques de decks hors ligne (v0.3-b).** Dans `analyze`, en Python pur et testé : fenêtres
   par deck, seuil en joueurs distincts (requête SQL), variantes à 1–2 cartes, archétypes avec une
   ancre stable sur la saison, `P(B|A)` dérivée, constitution (coût, cycle, champions, évolutions,
   héros, tour). Le tout dans un snapshot séparé `decks-AAAA-MM-JJ.json`, lu par la tâche Claude
   (rapport), pas encore par le site. Table `roles.json` maintenue à la main pour les win conditions.
4. **Signaux (v0.3-c).** RISING/FALLING appliqués aux decks et archétypes, avec les seuils M39 et le
   seuil de joueurs ; NEW_DECK_EMERGING. Calibration sur ≥ 14 jours (critère de la roadmap).
5. **Site (v0.4).** Pages archétype puis pages deck, générées seulement au-dessus du seuil ; liste
   triable par segment et par fenêtre ; filtre client « contient ces cartes » ; bloc « cartes souvent
   jouées avec » sur la page carte. Export de saison des decks rattaché à v0.2.1.

## 10. Écarts / propositions GDD

| # | Mécanique | Ce que dit la spec | Proposition | Pourquoi |
|---|---|---|---|---|
| E1 | M14, M31 | « 2 = héros (champ inconnu [J0]) » ; `card_variant` range tout `evolutionLevel ≥ 1` en évolution | `evolutionLevel = 1` → évolution, `= 2` → héros ; `maxEvolutionLevel` est un champ de bits (1 évolution, 2 héros, 3 les deux). Correction du code puis rejeu de l'archive (M16) | 57 616 observations de cartes « héros seul » avec `evolutionLevel = 2`, aucune avec 1 ; `hero_appearances` vaut 0 et `evo_share` est faussé sur le site v1 |
| E2 | M38 (pour les decks, v0.3) | `USAGE_MIN_DECKS = 200` porte sur Σdecks du segment | pour un deck, une variante ou un archétype, ajouter un seuil de **joueurs distincts** sur la fenêtre (proposition : `DECK_MIN_PLAYERS = 5` [CAL]) en plus de `WINRATE_MIN_GAMES` | le seuil de dénominateur est toujours atteint ; un seuil en apparitions ne protège pas un joueur au-delà d'un jour (§2.7) |
| E3 | §5.1 / M41 (`*_daily_*` jamais purgées) | `card_daily_*` sont conservées sans purge | `deck_daily_stats` purgée avec la saison, et conservée par l'export v0.2.1 | sans purge, +92 Mo par an (18 points de quota) |
| E4 | v0.3 « co-occurrence » | aucune forme physique spécifiée | pas de table de paires : dérivation à partir des comptes par deck | une table de paires coûterait ≈ 9 points de quota au pic et ferait passer la base au-dessus du seuil `degraded` |
| E5 | M13 (`DECK_HASH_INCLUDES_VARIANTS = false`) | inchangé | garder `false` | l'évolution ou le héros dépend du slot, pas d'une autre carte ; inclure les variantes multiplierait les decks distincts et diviserait des volumes déjà faibles |

## 11. Limites de l'étude

- Deux jours mesurés seulement, dans la même saison et à 3 jours d'écart. Les extrapolations à
  7 jours et à la saison sont des **ordres de grandeur**, encadrés par deux modèles. Elles sont à
  confirmer pendant l'étape 2 de §9, sur ≥ 14 jours.
- Le 2026-11-17 est partiel avant 10:45 UTC (début du MVP). Le 2026-11-14 vient d'une sonde J0 horaire,
  plus dense que la cadence de 2 h. La tolérance M11 est approchée (même paire de tags, ±2 s).
- Les tailles de lignes Postgres sont calculées, pas mesurées sur une base.
- Le catalogue des cartes vient des battlelogs, pas de `/cards` : les cartes jamais jouées pendant
  l'échantillon n'y figurent pas.
