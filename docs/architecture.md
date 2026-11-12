# Clash Royale Meta Tracker — Architecture technique

## 1. Objectif

Construire un outil capable de détecter les évolutions du méta de Clash Royale à partir des données publiques de l'API officielle.

L'objectif principal est d'identifier :

- les cartes de plus en plus utilisées ;
- les cartes de moins en moins utilisées ;
- les changements rapides de popularité ;
- les évolutions du taux de victoire ;
- les decks émergents ;
- les synergies entre cartes ;
- les différences de méta entre le Top 100, Top 500 et Top 1000 ;
- les changements de méta susceptibles de se généraliser dans les jours suivants.

L'IA intervient principalement comme **couche d'analyse et d'interprétation**, et non comme moteur de calcul statistique.

---

## 2. Stratégie de collecte

### Population analysée

Chaque jour, récupérer le **Top 1000 joueurs** du classement pertinent.

Pour chaque joueur :

1. récupérer son `battlelog` ;
2. sélectionner les combats réalisés le jour même ;
3. conserver les **10 combats les plus récents du jour** ;
4. dédupliquer les combats lorsqu'un même match apparaît dans les logs des deux joueurs ;
5. extraire les 8 cartes de chaque deck ;
6. stocker les données brutes.

Volume théorique maximal :

- 1 000 joueurs ;
- 10 combats par joueur ;
- jusqu'à 10 000 observations de combats par jour ;
- jusqu'à 80 000 apparitions de cartes par jour si chaque deck contient 8 cartes.

### Fréquence de collecte

Ne pas limiter la collecte à une seule exécution quotidienne.

Effectuer plusieurs passages dans la journée afin de réduire la dépendance au moment exact où les battlelogs sont interrogés.

---

## 3. Architecture globale

```text
                 Clash Royale API
                       │
                       ▼
              ┌─────────────────┐
              │  Collector      │
              │  automatique    │
              └────────┬────────┘
                       │
                 données brutes
                       │
                       ▼
              ┌─────────────────┐
              │    PostgreSQL   │
              │                 │
              │ joueurs         │
              │ combats         │
              │ decks           │
              │ cartes          │
              │ snapshots       │
              └────────┬────────┘
                       │
                       ▼
              ┌─────────────────┐
              │ Analytics Engine│
              │                 │
              │ usage           │
              │ winrate         │
              │ tendances       │
              │ decks           │
              │ associations    │
              │ anomalies       │
              └────────┬────────┘
                       │
                       ▼
              ┌─────────────────┐
              │    AI Analyst   │
              │                 │
              │ interprétation  │
              │ explications    │
              │ rapports        │
              │ alertes         │
              └────────┬────────┘
                       │
              ┌────────┴────────┐
              ▼                 ▼
       ┌──────────────┐   ┌──────────────┐
       │ REST API     │   │ Notifications│
       └──────┬───────┘   └──────────────┘
              │
              ▼
       ┌──────────────┐
       │  Dashboard   │
       └──────────────┘
```

---

## 4. Philosophie : statistiques d'abord, IA ensuite

Les calculs déterministes ne doivent pas être confiés au LLM.

Par exemple :

> « L'utilisation de la carte X est passée de 8,2 % à 11,7 %. »

Ce calcul doit être effectué par PostgreSQL/Python.

L'IA intervient ensuite pour répondre à des questions comme :

> « Pourquoi cette carte monte-t-elle ? »

ou :

> « Qu'est-ce qui est en train de changer dans le méta aujourd'hui ? »

Cela permet d'avoir :

- des statistiques reproductibles ;
- des résultats vérifiables ;
- des coûts IA réduits ;
- une meilleure robustesse ;
- une séparation claire entre données et interprétation.

---

# 5. Base de données PostgreSQL

## Table `players`

Informations courantes sur les joueurs.

```text
player_tag
name
current_rank
trophies
arena
clan_tag
last_seen
```

## Table `player_rankings`

Historique du classement.

```text
date
player_tag
rank
trophies
```

Cette table permettra notamment de déterminer si une carte est davantage utilisée par :

- Top 100 ;
- Top 500 ;
- Top 1000.

---

## Table `battles`

Une ligne par combat.

```text
battle_id
battle_time
game_mode
arena
player_tag
opponent_tag
player_crowns
opponent_crowns
winner
```

---

## Table `battle_decks`

Association entre un combat et le deck utilisé.

```text
battle_id
player_tag
card_1
card_2
card_3
card_4
card_5
card_6
card_7
card_8
```

### Variante recommandée

Pour faciliter les analyses SQL, utiliser plutôt une table normalisée :

## Table `battle_cards`

```text
battle_id
player_tag
card_id
```

Un deck produit alors 8 lignes.

Cette structure est préférable pour les analyses de fréquence et de co-occurrence.

---

# 6. Conservation des données brutes

Il est important de conserver les données originales issues de l'API.

Ne pas stocker uniquement une agrégation comme :

```text
Carte X = 12,4 %
```

Conserver également les combats individuels.

Avantage :

si l'algorithme de calcul change dans trois semaines, tout l'historique peut être recalculé sans refaire les appels à l'API.

---

# 7. Statistiques quotidiennes

Créer une table analytique :

## `card_daily_stats`

```text
date
card_id
games
appearances
usage_rate
wins
losses
win_rate
```

Exemple :

```text
date        = 2026-09-06
card_id     = Card X
games       = 8421
appearances = 1032
usage_rate  = 12.25%
wins        = 563
win_rate    = 54.55%
```

---

# 8. Analyse des tendances

Pour chaque carte, calculer au minimum :

```text
usage_today
usage_yesterday
usage_3d_avg
usage_7d_avg
usage_14d_avg
usage_30d_avg
```

Puis :

```text
delta_24h
delta_7d
delta_14d
```

Mais ne pas se limiter à la différence entre deux jours.

Calculer également :

- momentum ;
- vitesse de progression ;
- accélération ;
- écart par rapport à la moyenne ;
- z-score/anomalie ;
- stabilité de la tendance.

Exemple :

```text
J-7    5,1 %
J-6    5,4 %
J-5    5,8 %
J-4    6,3 %
J-3    7,1 %
J-2    8,0 %
J-1    9,2 %
J     10,7 %
```

Ce profil indique une progression continue et potentiellement une accélération.

---

# 9. Trend Engine

Créer un moteur de détection des tendances.

Signaux possibles :

```text
RISING
FALLING
STABLE
BREAKOUT
REVERSAL
ANOMALY
```

Exemple de logique :

```text
if usage_zscore > 2:
    anomaly = true
```

Exemple de score :

```text
trend_score =
    0.40 * usage_momentum
  + 0.25 * acceleration
  + 0.20 * winrate_change
  + 0.15 * sample_confidence
```

Les coefficients devront être ajustés après observation de données réelles.

---

# 10. Segmentation du Top 1000

Ne pas traiter tous les joueurs comme une population homogène.

Calculer séparément les statistiques pour :

```text
Top 100
Top 500
Top 1000
```

Pour chaque segment :

```text
usage
winrate
trend
deck popularity
```

Exemple :

```text
Carte X

Top 100       18,4 %
Top 500       14,1 %
Top 1000       9,7 %
```

Cette information peut permettre de détecter une adoption précoce par les meilleurs joueurs.

---

# 11. Analyse des decks

Ne pas analyser uniquement les cartes individuellement.

Créer un identifiant canonique pour chaque deck.

Exemple :

```text
A-B-C-D-E-F-G-H
```

Après tri/canonicalisation, produire un hash :

```text
hash(deck)
```

Cela permet de suivre :

- popularité d'un deck ;
- taux de victoire ;
- évolution de la popularité ;
- apparition de nouveaux decks ;
- disparition de decks ;
- évolution des variantes.

---

# 12. Analyse des synergies entre cartes

Construire un système de co-occurrence.

Pour deux cartes A et B :

```text
P(B | A)
```

représente la probabilité de trouver B dans un deck lorsque A est présente.

Cela permet de construire un graphe :

```text
             Carte A
            /                  /               Carte B ------ Carte C
         |             |
         |             |
      Carte D ------ Carte E
```

Les connexions fortes indiquent des associations fréquentes.

Le système doit surtout suivre **l'évolution de ces associations dans le temps**, afin de détecter les nouvelles synergies.

---

# 13. Détection de nouveaux decks

Comparer les compositions de decks au fil du temps.

Exemple :

```text
Deck historique
X / A / B / C / D / E / F / G

↓

nouvelle variante
X / A / B / C / D / E / H / G
```

Si une composition ou une variante apparaît de plus en plus souvent, le système peut générer :

```text
NEW_DECK_EMERGING
```

---

# 14. AI Analyst

Créer un agent spécialisé, par exemple :

```text
MetaAnalyst
```

L'agent ne reçoit pas les 10 000 battlelogs bruts.

Il reçoit un résumé structuré :

```json
{
  "period": "2026-09-06",
  "rising_cards": [],
  "falling_cards": [],
  "breakouts": [],
  "top_decks": [],
  "new_decks": [],
  "card_synergies": [],
  "top100_vs_top1000": []
}
```

Son rôle :

- interpréter les tendances ;
- expliquer les changements ;
- relier les cartes entre elles ;
- identifier les évolutions importantes ;
- générer les rapports ;
- produire des alertes compréhensibles.

---

# 15. Exemple de rapport IA

```text
META SHIFT DETECTED

Une évolution importante est observée autour de Carte X.

Son utilisation dans le Top 100 est passée de
7,8 % à 12,6 % en 7 jours (+61 %).

L'augmentation est principalement associée à :

• Carte A
• Carte B
• Carte C

Le phénomène est plus marqué dans le Top 100 que
dans le Top 1000, ce qui suggère une adoption initiale
par les meilleurs joueurs.

Le winrate est actuellement de 54,1 %, contre 51,8 %
il y a une semaine.

Signal : forte probabilité d'émergence dans le méta.
```

L'IA doit uniquement interpréter des données déjà calculées et vérifiables.

---

# 16. Alert Engine

Créer un moteur d'alertes indépendant de l'IA.

Types d'alertes :

```text
RISING_CARD
FALLING_CARD
BREAKOUT
NEW_DECK
WINRATE_ANOMALY
TOP100_ADOPTION
TREND_REVERSAL
```

Exemples :

```text
Carte X +40 % en 7 jours

Carte Y chute depuis 5 jours

Nouveau deck détecté

Carte Z fortement adoptée par le Top 100

Winrate inhabituellement élevé

Renversement de tendance
```

Destinations possibles :

- dashboard ;
- Discord ;
- Telegram ;
- email ;
- notification mobile.

---

# 17. Dashboard

## Vue principale

```text
META TODAY

🚀 Rising
Card X       +42 %
Card Y       +31 %
Card Z       +19 %

📉 Falling
Card A       -27 %
Card B       -18 %

🔥 Breakouts
Deck X
Deck Y

🏆 Top decks
...
```

## Page carte

```text
CARD X

Usage
────────────────────╮
                    ╰───────

Winrate
───────────────────────────

Top 100       14,2 %
Top 500       11,8 %
Top 1000       9,4 %

Most associated cards
A ██████████
B ████████
C ██████

Trend: STRONG RISING
```

---

# 18. Pipeline quotidien

```text
00:00
  ↓
Update Top 1000
  ↓
Collect battlelogs
  ↓
Deduplicate
  ↓
Store raw data
  ↓
Calculate daily statistics
  ↓
Calculate 3/7/14/30-day trends
  ↓
Detect anomalies
  ↓
Detect deck evolution
  ↓
Detect card synergies
  ↓
Generate Meta Snapshot
  ↓
AI Analyst
  ↓
Generate report
  ↓
Alerts
```

La collecte réelle doit toutefois être exécutée plusieurs fois par jour.

---

# 19. Déduplication des combats

Point critique.

Si :

```text
Joueur A
vs
Joueur B
```

apparaît dans le battlelog de A et dans celui de B, il ne faut compter qu'un seul combat.

Il faut construire un identifiant de combat robuste à partir des informations disponibles dans la réponse API.

Cette étape doit être effectuée **avant toutes les statistiques**.

---

# 20. Architecture logicielle recommandée

## Stack

| Composant | Technologie |
|---|---|
| Collecteur | Python |
| Backend | FastAPI |
| Base de données | PostgreSQL |
| Jobs | Celery + Redis ou cron |
| Analytics | Python + SQL |
| IA | API LLM |
| Frontend | Next.js |
| Graphiques | Recharts |
| Cache | Redis |
| Déploiement | Docker |

Ne pas utiliser Kubernetes au début.

---

# 21. Évolution vers la prédiction

Après plusieurs semaines de données historiques, ajouter un modèle prédictif.

Exemple :

```text
Carte X

Utilisation actuelle       8,2 %
Momentum                   +1,4 %/jour
Top 100 adoption           élevée
Winrate                    54,3 %
Synergie avec A            forte

Prediction J+7             12,7 %
Confidence                  78 %
```

Objectif :

> prédire quelles cartes ou quels decks sont susceptibles de progresser dans les prochains jours.

Cette fonction doit être ajoutée après avoir accumulé suffisamment de données historiques.

---

# 22. Architecture finale

```text
                 CLASH ROYALE API
                        │
                        ▼
               ┌─────────────────┐
               │ Collector       │
               │ Python          │
               └────────┬────────┘
                        ▼
               ┌─────────────────┐
               │ Raw PostgreSQL  │
               └────────┬────────┘
                        ▼
               ┌─────────────────┐
               │ Analytics       │
               │ Engine          │
               └────────┬────────┘
                        │
          ┌─────────────┼──────────────┐
          ▼             ▼              ▼
       Cards          Decks         Synergies
          │             │              │
          └─────────────┼──────────────┘
                        ▼
                ┌───────────────┐
                │ Trend Engine  │
                └───────┬───────┘
                        ▼
                ┌───────────────┐
                │ META SNAPSHOT │
                └───────┬───────┘
                        ▼
                ┌───────────────┐
                │   AI Analyst  │
                └───────┬───────┘
                        ▼
          ┌─────────────┴─────────────┐
          ▼                           ▼
      Dashboard                    Alerts
```

---

# 23. Plan de développement recommandé

### Phase 1 — Collecte

Objectif : vérifier la faisabilité et la qualité des données.

- connexion à l'API ;
- récupération du classement ;
- récupération des battlelogs ;
- déduplication ;
- PostgreSQL ;
- collecte automatique.

### Phase 2 — Statistiques

- usage des cartes ;
- winrate ;
- Top 100 / 500 / 1000 ;
- tendances 3/7/14/30 jours ;
- premiers signaux de hausse/baisse.

### Phase 3 — Analyse du méta

- decks ;
- variantes ;
- co-occurrences ;
- synergies ;
- nouveaux decks ;
- anomalies ;
- Meta Score.

### Phase 4 — IA

- génération du rapport quotidien ;
- explication des changements ;
- analyse des causes probables ;
- synthèse du méta ;
- génération d'alertes intelligentes.

### Phase 5 — Prédiction

- modèles temporels ;
- prédiction de popularité ;
- prédiction de decks émergents ;
- score de confiance ;
- détection précoce des changements de méta.

---

# 24. Priorité absolue

Le premier objectif du projet ne doit pas être l'IA.

Il doit être :

> **obtenir un historique fiable, suffisamment fréquent et correctement dédupliqué des combats du Top 1000.**

Une fois cette base constituée, les statistiques, la détection de tendances, l'analyse des decks et l'IA peuvent être ajoutées progressivement.

Le risque principal du projet est donc la **disponibilité, la fraîcheur, la représentativité et la qualité des données de l'API**, plus que la partie IA.
