# Journal des décisions

Décisions prises en démarrant la Phase 1, et points ouverts à valider sur données réelles.

## D1 — Classement de référence : Path of Legend
Le Top 1000 « pertinent » est celui du **Path of Legend** (mode classé), pas le classement trophées.
Configurable via `CR_RANKING_SOURCE=trophies`. Le snapshot stocke `elo_rating` et `trophies`.

## D2 — Identifiant de combat
`battle_id = sha256(battleTime | type | gameMode.id | tags camp 1 triés | tags camp 2 triés)`, les deux camps
étant eux-mêmes triés. Indépendant du battlelog d'origine, fonctionne en 2v2.
Les camps sont canonisés (camp 0 = camp dont les tags trient en premier) et le JSON brut est stocké dans cette
orientation : les deux observations d'un même combat produisent exactement les mêmes lignes.

**À vérifier sur données réelles** : que `battleTime` est strictement identique dans les deux battlelogs.
Le check `suspected_duplicates` (`crmeta check`) détecte les paires de mêmes joueurs à < 5 s d'écart avec des ids
différents. Le check `double_observed_share` mesure la part de combats vus par les deux joueurs (preuve que la
déduplication joue réellement).

## D3 — On stocke tout, on échantillonne à la lecture
La spec demande « les 10 combats les plus récents du jour ». Avec plusieurs passages par jour, appliquer ce filtre
à l'écriture rendrait le résultat dépendant de l'heure des passages et perdrait des données.
→ Tous les combats renvoyés sont stockés ; la règle est une **vue SQL** (`v_sampled_battles`), modifiable et
recalculable à tout moment (principe §6). Elle partitionne par **joueur × jour UTC × type de combat**, pour que
les parties amicales / 2v2 ne prennent pas la place des parties classées.

## D4 — Résultat d'un combat
Couronnes ; à égalité, signe de `trophyChange` si présent ; sinon `draw`. Les tie-breaks aux PV de tour en
Path of Legend sans `trophyChange` sont donc comptés `draw` — à mesurer sur données réelles.

## D5 — Évolutions et tour
`evolutionLevel` est conservé par carte (`battle_cards.evolution_level`) : « Chevalier » et « Chevalier évolué »
pourront être analysés séparément. Le `deck_hash` ne dépend que des 8 identifiants de cartes ; une variante
« deck + évolutions » pourra être dérivée sans recollecte. Les cartes de tour sont dans une table séparée.

## D6 — Taille du stockage brut
`iconUrls` est retiré du JSON brut (redondant, ~moitié du volume). Tout le reste est conservé.

## D7 — Fréquence
Un passage toutes les 4 h par défaut (`CR_COLLECT_EVERY_MIN`). Un battlelog contient ~25-30 combats ; un joueur
du Top 1000 peut en jouer davantage en 4 h lors des pics → la couverture réelle se lit dans `collection_runs`
et pourra justifier un passage plus fréquent.

## Points ouverts
- Limite de débit réelle de la clé API (défaut prudent : 15 req/s, 8 en parallèle → ~1 000 joueurs en ~1-2 min).
- Gestion des changements de saison Path of Legend (reset du classement).
- Biais de population : les adversaires d'un joueur du Top 1000 ne sont pas forcément dans le Top 1000 ;
  la segmentation par rang (Phase 2) devra choisir entre « decks des joueurs suivis » et « tous les decks ».
