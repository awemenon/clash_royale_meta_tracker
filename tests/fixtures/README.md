# Fixtures (hors réseau)

Réponses de l'API Clash Royale **fabriquées** au format de l'API officielle
(générées une fois, puis figées). Les tags et noms sont fictifs. Aucun appel réel.

| Fichier | Contenu | Règles visées |
|---|---|---|
| `ranking_page_1.json`, `ranking_page_2.json` | Classement Path of Legends paginé (3 + 2 joueurs, curseur `after` puis curseur vide) | M1, M15, M24 |
| `battlelog_20RQJ8PY.json` (joueur A, rang 1) | 8 entrées : combat A–B vu des deux côtés, revanche A–B à égalité (+4 min 12 s), combat contre un joueur hors classement, `riverRacePvP`, `friendly`, et 3 entrées **synthétiques** invalides : 2v2 en `pathOfLegend`, deck à 7 cartes, `battleTime` illisible | M7 (a–d), M8, M9, M10, M11 |
| `battlelog_9CYV2L0G.json` (joueur B, rang 2) | Les deux combats A–B **en miroir** (même `battleTime`, couronnes inversées) + un combat B–D | M9 (symétrie), M10 (fusion seen_by), M19 (dup intra-passage) |
| `battlelog_8QVU2CGL.json` (joueur D, rang 4) | 25 entrées espacées de 14 min, dont 4 `riverRacePvP`. **Non plein** depuis D33 (`BATTLELOG_CAPACITY = 30`) | M23, passage hors réseau de `test_probe` |
| `t27_full30.json` | Log **plein** : les 25 entrées de `8QVU2CGL` plus 5 `pathOfLegend` plus anciennes (30 entrées, D33) | M20 (log plein, recouvrement, trou) |
| `error_403.json`, `error_404.json`, `error_429.json` | Corps d'erreur de l'API | M5 |
| `cards.json` | Réponse `/cards` **fabriquée** : 4 cartes dans le désordre (dont Knight avec icônes d'évolution et de héros), 1 entrée synthétique à `id` non entier, 1 `supportItems` (tour, hors v1) | §11.3, T32 |

Joueurs classés sans fichier de log (`#YVJ2C8Q0`, `#LQ8CVPJ2`) : le transport simulé
doit répondre 404 (`error_404.json`), ce qui teste `players_404` (M17).

Valeurs à confirmer en J0 (et à refléter ici ensuite) : valeur exacte de `type`,
format de `battleTime`, champ d'évolution (`evolutionLevel`), marqueur de héros
(absent ici), `supportCards` pour la tour, échelle des niveaux (`level`/`maxLevel`
par rareté). Quand la sonde aura tourné, remplacer ou compléter ces fichiers par des
extraits réels anonymisés (tags conservés, noms retirés).
