# Parcours visiteur et écrans — CR Meta Tracker (site v1)

> Propriétaire unique : **ui-designer** (UX/UI). Les restructurations sont tranchées par le **director** (impact fort : avis de l'humain, D90 (3)).
> Répond aux besoins utilisateur `J1`–`J15` du GDD v2.10 (§10.7 bis). Ici, « joueur » = **visiteur** du site public en lecture seule.
> Version : **1 — 2026-11-18** (lot L76, D90, D92). Design system de référence : v1.4 (`docs/DESIGN_SYSTEM.md`).
> **Aucun changement du code du site dans ce lot** (ouverture publique le 2026-11-19, D90 (3)) : tout ce qui suit est mesuré sur le site réel v1.3 et proposé pour après l'ouverture.

## 0. Méthode de mesure

- **Site réel** : `site/` construit avec `SITE_ALLOW_FIXTURE=1 npm run build` (fixture « collecte », jour `D` = 20/11/2026, 25 cartes, 15 signaux) et, pour le jour d'ouverture, avec `SITE_DATA_DIR=test/fixtures/j0` (aucun signal, fenêtre 7 j incomplète). Servi en statique, mesuré dans Chromium (Playwright), thème sombre, icônes bloquées (repli, même taille).
- **Formats** : mobile **360 × 740 px** ; bureau **1280 × 800 px**.
- **Étapes** = actions du visiteur (un toucher ou clic, un choix dans un sélecteur, une saisie) **+ écrans défilés** (distance de défilement ÷ hauteur de fenêtre, à 0,1 près). Point de départ : l'arrivée sur l'accueil `/`, en haut de page.
- Les positions « réelles » excluent le bandeau « Données synthétiques d'exemple » (66 px à 360, 42 px au bureau), absent du site public.
- **≈ 125 cartes** en production (la fixture en a 25) : les distances de S2 sont extrapolées avec la hauteur de rangée mesurée (99 px à 360, 82 px au bureau).
- Positions mesurées (haut de l'élément, en px depuis le haut de la page) :

| Repère | v1.3, 360 | v1.3, bureau | Proposé (maquette), 360 | Proposé, bureau |
|---|---|---|---|---|
| S1 : liste RISING | 440 | 299 | 634 | 477 |
| S1 : liste FALLING | 1 898 | 945 | 1 759 | **477** (colonnes) |
| S1 : liste ANOMALY | 2 848 | 1 393 | 2 271 | **477** |
| S1 : « Les 10 cartes les plus jouées » | 3 297 | 1 674 | 2 663 | 1 634 |
| S1 : hauteur de page | 5 017 | 3 012 | ≈ 4 050 | ≈ 2 790 |
| S1 : cartes de signal / nombres affichés | 15 / 355 | 15 / 355 | **6 / 297** | 6 / 297 |
| S2 : 1re rangée du tableau | 908 | 558 | 972 (recherche active : 1 rangée) | 658 |
| S2 : tuiles KPI (hauteur) | 336 | 147 | 258 | 147 |
| S3 : tableau Top 100 → tableau Top 1000 (même fenêtre) | 472 → 1 790 | 335 → 1 448 | 3 segments dans **un** tableau à 610 | à 413 |
| S3 : « Courbes » / « Signaux des 14 derniers jours » | 2 239 / 4 931 | 1 885 / 3 744 | 1 action (« Aller à ») | 1 action |
| En-tête 360 px, sombre → clair (B16) | 97 → 107 | 53 → 53 | 97 → 97 | 53 → 53 |

## 1. Tâches du visiteur

Du plus fréquent au plus rare. Étapes **mesurées sur le site réel v1.3** ; « → » donne la valeur avec les propositions de §5 (R…).

| ID | Tâche | Besoins | Fréquence | Étapes 360 px (v1.3 → proposé) | Étapes bureau (v1.3 → proposé) |
|----|-------|---------|-----------|--------------------------------|--------------------------------|
| PA1 | Savoir ce qui bouge aujourd'hui (lire toutes les listes de signaux, ou savoir qu'il n'y a rien) | J1, J3, J9, J10 | chaque visite | 0 action + **3,5 écrans** (15 cartes de signal) → 0 action + **2,6 écrans** (6 cartes) ; le nombre de signaux de chaque type est lu dans le 1er écran (R3) | 0 + 1,1 écran, FALLING et ANOMALY hors du 1er écran → 0 + 1,0 écran, **les trois types dans le 1er écran** |
| PA1b | Même tâche le jour de l'ouverture (signaux pas encore calculables, Q32) | J1, J3 | chaque visite, jusqu'au 6e jour valide | 0 + 0 écran, mais **trois « Aucun signal au-dessus des seuils aujourd'hui »** : le visiteur conclut à tort que rien ne bouge → 0 + 0, texte juste et date des premiers signaux (R2) | idem |
| PA2 | Repérer les signaux précoces (Top 100 d'abord, contradictoires) | J2 | chaque visite | 1re carte « Top 100 d'abord » = **7e carte** de RISING, à 1,0 écran ; peut sortir de la liste (tri par \|z\|, max 10) ; « contradictoires » non marqué sur S1 → **1re carte** de sa liste, 1er écran (R5) | 3e rangée de la grille → 1re carte |
| PA3 | Vérifier que les chiffres sont à jour et complets | J3 | chaque visite | 0 + 0 (bloc de fraîcheur en tête de chaque page, 4 lignes) → inchangé (5 lignes avec R1) | 0 + 0 |
| PA4 | Voir l'état du méta d'un segment (10 cartes les plus jouées) | J4, J9, J10 | souvent | 1 action (segment) + **3,8 écrans** → **2 actions** (« Aller à », segment) + 0 écran (R3) | 1 + 1,3 → 2 + 0 |
| PA5 | Trouver une carte précise parmi ≈ 125 | J5 | souvent | 3 actions (Cartes, tri « Carte », toucher la carte) + **≈ 8,4 écrans en moyenne, 16,7 au pire** (≈ 12 400 px de tableau) ; la recherche du navigateur mobile est cachée dans un menu → **3 actions** (saisir, valider, toucher) **+ 0,5 écran** (R6) | 3 actions si le visiteur connaît Ctrl+F (le tableau défile dans un cadre de 598 px pour 10 250 px de rangées) → 3 actions, 0 écran, sans raccourci à connaître |
| PA6 | Voir l'historique d'une carte (courbes, signaux des 14 j) | J6, J9 | souvent | PA5 + 2,0 écrans (courbes) ou 5,7 écrans (signaux 14 j) → PA5 + 1 action (« Aller à », R8) | PA5 + 1,4 / 3,7 écrans → PA5 + 1 action |
| PA7 | Comparer les cartes d'un segment sur une fenêtre (tri, filtre de signal) | J7, J9, J13 | souvent | 4 actions (Cartes, segment, fenêtre, tri), 1re rangée sous la ligne de flottaison (908 px) ; filtre de signal : 1 action depuis S1 mais lien à ≥ 1,5 écran → inchangé, tuiles plus courtes (R7) | 4 actions → inchangé |
| PA8 | Comparer une carte entre segments (même fenêtre) et entre fenêtres | J8, J2 | souvent | depuis S3 : 0 action mais **1,8 écran** entre Top 100 et Top 1000, aller-retour, jamais visibles ensemble → **0 action, 0,2 écran** : les 3 segments sur 7 j dans un tableau (R8) | 1,4 écran → 0 |
| PA9 | Juger la fiabilité d'un chiffre sans quitter l'endroit | J9, J10 | chaque chiffre | 0 (n, intervalles, « faible confiance » sur place) ; S3 : 33 notes en italique sur 2–3 lignes → 0, notes en romain (R9) | 0 |
| PA10 | Comprendre la méthode | J11, J10 | rare | 1 action (navigation « Méthode » ou lien « pourquoi une référence ») | 1 |
| PA11 | Savoir d'où viennent les données, qui publie, vie privée | J12 | rare | 1 action (« Mentions », navigation ou pied de page) ; mention de fans sur chaque page | 1 |
| PA12 | Retrouver ou partager la vue regardée | J13 | souvent | 0 action dans le site (adresse de la vue, Précédent / Suivant) | 0 |
| PA13 | Changer de thème | J14 | rare | 1 action ; à 360 px **le contenu descend de 10 px** (B16) → 1 action, aucun décalage (R10) | 1 |
| PA14 | Savoir quand revenir (heure de mise à jour) | J15 | rare | **impossible** (aucune heure affichée, Q34) → 0 + 0, lue dans le bloc de fraîcheur (R1) | impossible → 0 |

Chaque besoin `J1`–`J15` est servi par au moins une tâche (critère documentaire du §10.9) : J14 est transversal (360 px, deux thèmes, clavier, sans JavaScript ; règles de §4) et porté explicitement par PA13.

## 2. Carte du parcours

État v1.3 (inchangé par ce lot) :
```
Arrivée ─→ S1 Accueil ─┬─ (lire) signaux RISING / FALLING / ANOMALY ─→ S3 Carte (nom de carte)
                       │                     └─ « Liste complète : Top S (n) » ─→ S2 filtrée par signal
                       ├─ (défiler ≈ 4 écrans) 10 cartes les plus jouées ─→ S3 Carte
                       │                     └─ « Toutes les cartes du Top S » ─→ S2
                       └─ navigation : Accueil · Cartes (S2) · Méthode (S4) · Mentions (S5) · [Thème]
S2 Cartes ─→ tri / segment / fenêtre (URL) ─→ S3 Carte ─→ saisons (pages statiques)
S2 « pourquoi une référence » ─→ S4 Méthode ; pied de page de toutes les pages ─→ S5 Mentions
```
Proposé (R3, R6, R8 ; navigation principale inchangée) :
```
Arrivée ─→ S1 Accueil ─┬─ « Aller à : ▲ RISING (k) · ▼ FALLING (k) · ◆ ANOMALY (k) · Cartes les plus jouées »
                       ├─ « Chercher une carte » ─→ S2 ?q=… (1 rangée) ─→ S3 Carte
                       ├─ signaux regroupés par carte ─→ S3 Carte ; « Liste complète » ─→ S2 filtrée
                       └─ 10 cartes les plus jouées ─→ S3 / S2
S3 Carte ─┬─ « Les trois segments sur 7 j » (tête de page)
          └─ « Aller à : Les 3 segments · Par fenêtre · Courbes · Signaux (14 j) »
```

## 3. Inventaire des écrans

| Écran | Rôle (une phrase) | Tâches servies | Maquette | Statut |
|-------|-------------------|----------------|----------|--------|
| S1 Accueil, méta du jour `/` | Dire en un coup d'œil ce qui bouge aujourd'hui, avec quelle confiance, et ouvrir sur les cartes et les segments. | PA1, PA1b, PA2, PA3, PA4, (PA5 avec R6) | `docs/design/screens/l76-s1-accueil.html`, `l76-s1-ouverture.html` | actif ; **contenu proposé** (R4 regroupement, R6 recherche : à trancher) |
| S2 Tableau des cartes `/cartes` | Classer, filtrer et retrouver les cartes d'un segment sur une fenêtre. | PA5, PA7, PA9, PA12 | `docs/design/screens/l76-s2-cartes.html` | actif ; **ajout proposé** (R6, R7) |
| S3 Page d'une carte `/cartes/{id}` (+ pages de saison) | Tout savoir d'une carte : segments, fenêtres, courbes, signaux récents. | PA6, PA8, PA9 | `docs/design/screens/l76-s3-carte.html` | actif ; **ajout proposé** (R8) |
| S4 Méthode `/methode` | Expliquer les définitions, les seuils lus dans le snapshot et les limites. | PA10 | — (inchangé) | actif |
| S5 Mentions `/mentions` + pied de page | Dire qui publie, d'où viennent les données et ce qui est fait de la visite. | PA11 | — (inchangé) | actif |
| En-tête commun | Marque, navigation, bouton de thème, sur chaque page. | PA10, PA11, PA13 | `docs/design/screens/l76-entete.html` | actif ; correctif mineur (R10) |

Aucun écran n'est ajouté, fusionné ni supprimé. Option écartée : retirer « Mentions » de la navigation principale (déjà dans le pied de page) pour alléger l'en-tête à 360 px ; elle changerait la navigation principale pour un gain faible (R10 suffit à B16).

## 4. Règles de parcours

1. **La tâche quotidienne (PA1) se lit sans aucune action** : à l'arrivée sur S1, le visiteur voit la fraîcheur, et le nombre de signaux de chaque type dans le 1er écran, à 360 px comme au bureau (cible après R3/R4).
2. **Rien n'est muet ni trompeur** : une liste vide a toujours un texte ; « rien au-dessus des seuils » et « pas encore mesurable » sont deux textes différents (R2, Q32).
3. **Une carte se trouve en 3 actions au plus depuis n'importe quelle page**, sans défiler plus d'un écran, à 360 px (cible J5 : < 15 s ; R6).
4. **On compare sans mémoriser** : deux chiffres à comparer (segments, fenêtres) doivent être visibles dans le même écran (R8).
5. **La fiabilité se lit sur place** : `n`, intervalle, « faible confiance », « référence globale », statut de fenêtre restent à côté du chiffre ; aucune valeur sous le seuil (M38).
6. **Aucune tendance hors signaux** (M38) : regrouper ou réordonner ne colore jamais un delta ou un écart ; l'accent ne porte jamais de tendance.
7. **Chaque vue a son adresse** (segment, fenêtre, tri, filtre, et la recherche si R6 est retenue) ; Précédent la rend ; un paramètre invalide donne la vue par défaut.
8. **Sur chaque page** : lien d'évitement, bloc de fraîcheur et bandeaux (M42), bouton de thème (M45), mention de fans (S5).
9. **Rien ne bouge sous le doigt** : basculer le thème, charger une icône ou filtrer ne décale pas la lecture (B16, D86 (2)).
10. **Sans JavaScript, tout reste lisible** : mêmes textes ; une commande qui exige JavaScript est masquée ou a un repli (formulaire GET pour la recherche).

## 5. Revues de parcours

### Revue L76 — parcours du site v1 avant ouverture — 2026-11-18
- **Besoins concernés :** J1–J15, en priorité ceux que D92 (3) signale mal servis : J1 au lancement, J5, J15, J8/J2, charge de S1 ; plus les remarques reportées en D84 (B16, RISING à 4,57:1 au survol, notes italiques de S3, tuile « Adversaires hors segment »).
- **Options envisagées :**
  1. *Intégrer aux écrans existants* (rangées « Aller à », recherche, tableau des 3 segments, regroupement des signaux) ;
  2. *Ajouter un écran* « Index des cartes » (liste alphabétique de 125 noms avec ancres A–Z) pour J5 : fonctionne sans JavaScript, mais ajoute une page, une entrée de navigation et une étape ; écarté au profit d'une recherche intégrée à S1/S2, avec la recherche du navigateur en repli sans JavaScript ;
  3. *Restructurer* : scinder S1 en « Signaux » et « Méta du segment » (écarté : J1 et J4 se lisent à la suite, et R3 donne l'accès direct sans page de plus) ; retirer « Mentions » de la navigation (écarté, §3) ; un onglet par fenêtre sur S3 (écarté : demande JavaScript et masque les autres fenêtres ; R8 suffit).
- **Choix et raison :** option 1, propositions R1–R11 ci-dessous. Aucun écran ajouté ni supprimé, navigation principale inchangée. Gains mesurés : PA1 3,5 → 2,6 écrans à 360 (15 → 6 cartes de signal, 355 → 297 nombres sur S1) et les trois types dans le 1er écran au bureau ; PA4 3,8 écrans → 0 (+1 action) ; PA5 ≈ 8,4 écrans → 0,5 ; PA8 1,8 écran → 0,2 ; PA14 impossible → 0.
- **Coût assumé :** à 360 px, la rangée « Aller à » et le champ de recherche repoussent la 1re carte de signal de ≈ 190 px (440 → 634) ; compensé par les nombres de signaux lus dans la rangée « Aller à » dès le 1er écran. Si R6 n'est pas retenue sur S1, ce coût tombe à ≈ 60 px.
- **Type de changement :** R4 et R6 sont des **restructurations à trancher** (contenu de l'accueil et tâche fréquente PA5 modifiés, nouveau paramètre d'URL) → director puis humain. R1, R2, R3, R5, R7, R8 : impact faible, décision du director, textes à faire passer par la spec. R9, R10, R11 : mineurs, appliqués par le ui-designer après l'ouverture (design system v1.5).
- **Effet sur les tâches :** voir §1 (colonne « v1.3 → proposé »).

#### Constats de l'audit (site réel v1.3)

| # | Écran | Constat | Besoin | Mesure |
|---|---|---|---|---|
| A1 | S1 | **Le jour de l'ouverture**, les trois listes disent « Aucun signal au-dessus des seuils aujourd'hui » alors que rien n'est encore calculable (6 jours valides pour 3 j, 8 pour ANOMALY, 14 pour 7 j). Contresens sur l'état du méta. | J1, J3 | capture `reel-v1-3--s1-sans-signal--360.png` |
| A2 | S1 | **Charge** : 15 cartes de signal de 154 px à 360 (3 640 px de signaux), 355 nombres sur la page ; la même carte revient jusqu'à 4 fois (Witch : Top 1000 7 j **et** 3 j, Top 500 7 j **et** 3 j, Top 100 7 j). Le visiteur doit lui-même regrouper. J1 « en moins d'une minute » à 360 px : ≈ 3,5 écrans de cartes denses (10 nombres par carte) — tenable pour un habitué, pas pour un nouveau venu. | J1 | `reel-v1-3--s1--360.png` |
| A3 | S1 | La règle d'affichage de M39 (« pour un couple (carte, segment), le 7 j s'il existe, sinon le 3 j ; contradictoires marqués ») **n'est pas appliquée sur S1** (seulement sur S2 et dans les comptes « Liste complète ») ; la marque « contradictoires » n'apparaît pas sur S1. Ambiguïté de spec, voir écarts. | J1, J2 | `site/src/components/SignalList.astro` |
| A4 | S1 | Les signaux « Top 100 d'abord » ont un petit `N`, donc un petit `|z|` : triés par `|z|`, ils tombent en bas (Balloon : 7e sur 8) et peuvent sortir des 10 lignes. Le signal le plus précoce est le moins visible. | J2 | — |
| A5 | S1 | Le tableau des 10 cartes les plus jouées est à 3,8 écrans (360) sous les signaux, sans raccourci. FALLING et ANOMALY sont hors du 1er écran au bureau. | J4, J1 | — |
| A6 | S2 | **Trouver une carte** : tri sur « Carte » puis défilement de ≈ 12 400 px à 360 (125 × 99 px) ; au bureau, Ctrl+F marche mais n'est suggéré nulle part. Objectif J5 (< 15 s à 360 px) non tenu sans la recherche du navigateur. | J5 | — |
| A7 | S2 | Tuiles KPI à 360 : 336 px (la phrase « 60,0 % des decks face à un adversaire hors segment » en 24 px gras prend 3 lignes) ; 1re rangée à 908 px, sous la ligne de flottaison (740). Au lancement (fenêtre incomplète avec 6 dates), 495 px de tuiles. | J7, J9 | `reel-v1-3--s2--360.png` |
| A8 | S3 | Comparer une carte entre segments : 3 tableaux (un par segment, lignes = fenêtres) ; Top 100 et Top 1000 à 1,8 écran l'un de l'autre à 360, 1,4 au bureau : jamais visibles ensemble. | J8, J2 | `reel-v1-3--s3--360.png` |
| A9 | S3 | Page de 5 380 px à 360 sans sommaire : les signaux des 14 jours sont à 5,7 écrans. 33 notes en italique sur 2–3 lignes (« faible confiance, référence globale ») alourdissent les colonnes Écart et Winrate brut (D84). | J6, J9 | — |
| A10 | toutes | Aucune heure de mise à jour : le visiteur ne sait pas quand revenir (Q34). | J15 | — |
| A11 | en-tête | B16 : à 360 px, le passage au clair élargit le bouton (128 → 150 px), la marque passe sur 2 lignes, l'en-tête passe de 97 à 107 px, le contenu descend de 10 px. | J14 | mesuré aussi à 320, 390, 412, 768, 1280 px |
| A12 | S1, S3 | Symbole RISING en clair sur le fond de survol de rangée : **4,56:1** (calcul WCAG, `hsl(172 85% 24%)` sur `hsl(216 45% 90%)`), conforme sans marge. | J14 | — |

Ce qui marche et reste tel quel : bloc de fraîcheur en tête de chaque page (J3), liens « Liste complète : Top S (n) » (J7, 1 action), adresses de vue et Précédent (J13), fiabilité sur place (J9), S4 et S5 à 1 action (J11, J12), lisibilité sans JavaScript.

#### Propositions

Effort : **XS** < 1 h, **S** ≈ demi-journée, **M** ≈ 1 jour, **L** > 1 jour (code + tests + spec).

| ID | Proposition | Besoins | Tâches : étapes avant → après (360 / bureau) | Impact | Textes exacts nouveaux (à faire passer par la spec) | Fichiers concernés | Effort |
|----|-------------|---------|---------------------------------------------|--------|----------------------------------------------------|--------------------|--------|
| **R1** | Heure de mise à jour à la fin du bloc de fraîcheur, sur chaque page (Q34). Valeur **lue dans le snapshot** (comme la cadence, M42), jamais écrite en dur. | J15, J3 | PA14 : impossible → 0 / 0 | faible (director ; D92 a dit oui) | « · mise à jour chaque jour vers {ANALYZE_TIME_UTC} UTC » ; si la valeur manque, la partie est omise | `tracker/analyze` (publier `thresholds.ANALYZE_TIME_UTC = "03:50"`), `site/src/lib/freshness.ts` (+ test) | S |
| **R2** | Le jour où aucun signal n'est encore calculable (fenêtres de signal incomplètes dans tous les segments), un seul encadré remplace les trois « Aucun signal… » (Q32). Nombres et dates lus dans le snapshot. | J1, J3 | PA1b : 0 action, message faux → 0 action, message juste | faible (director ; D92 (2) : oui après l'ouverture) | « Pas encore assez de jours pour calculer des signaux. Jours valides consécutifs dans la saison : {k}. » puis « Premiers signaux possibles, s'il ne manque aucun jour : sur 3 jours le {date3} ; ruptures d'un jour (ANOMALY) le {dateA} ; sur 7 jours le {date7}. » (une date passée ou atteinte est omise ; dès qu'un type est calculable, sa liste revient avec ses textes actuels) | `tracker/analyze` (nouveau bloc `signal_readiness` : `k`, dates par type), `site/src/components/SignalList.astro`, `site/src/pages/index.astro`, `lib/signals.ts` (+ tests), `docs/snapshot.schema.json` | M |
| **R3** | Rangée « Aller à » sous le titre de S1 (nombres de signaux de chaque type + lien vers les 10 cartes) et en tête de S3. Liens d'ancre, sans JavaScript. | J1, J4, J6 | PA1 : nombres lus dans le 1er écran ; PA4 : 1 + 3,8 écrans → 2 + 0 (360), 1 + 1,3 → 2 + 0 (bureau) ; PA6 : 2,0 / 5,7 écrans → 1 action | faible (director) | S1 : « Aller à : » ; « ▲ RISING ({k}) », « ▼ FALLING ({k}) », « ◆ ANOMALY ({k}) » ; « Cartes les plus jouées ». S3 : « Aller à : », « Les 3 segments », « Par fenêtre », « Courbes », « Signaux (14 j) ». Nom accessible du repère : « Sur cette page ». `{k}` = même compte que l'en-tête de liste | `site/src/pages/index.astro`, `site/src/components/CardPage.astro`, `site/src/ui/components.css` (`.link-row` existant) | S |
| **R4** | **Signaux de S1 regroupés par carte** : une carte de signal par (carte, type), une ligne par segment ; règle d'affichage M39 appliquée sur S1 (7 j sinon 3 j, les deux marqués « contradictoires » s'ils s'opposent) ; cartes triées par le plus grand `|z|` de leurs lignes. Au bureau (≥ 60rem), les trois listes en trois colonnes. | J1, J2, J8 | PA1 : 3,5 → 2,6 écrans (360) ; 1,1 → 1,0 écran et 3 types dans le 1er écran (bureau) ; 15 → 6 cartes, 355 → 297 nombres | **fort : restructuration à trancher** (contenu de la page d'accueil, tâche quotidienne) | Compte de l'en-tête de liste : « ({mot}, {k} cartes) » / « ({mot}, 1 carte) » au lieu de « ({mot}, {n}) » (signaux) — ou garder le nombre de signaux, à trancher ; aucun autre texte (lignes identiques aux actuelles) | `site/src/components/SignalList.astro`, `site/src/lib/signals.ts` (regroupement : filtre et tri, aucun calcul) + tests, `site/src/ui/components.css` (`.signal-line`, colonnes) | M |
| **R5** | Dans chaque liste de S1, les cartes « Top 100 d'abord » passent **en tête** (puis `|z|` décroissant), et ne sont jamais coupées par `SITE_SIGNALS_MAX`. | J2 | PA2 : 7e carte à 1,0 écran → 1re carte, 1er écran | faible (director + game-designer : change la règle de tri de S1) | aucun | `site/src/lib/signals.ts` (`topSignals`) + tests ; GDD S1 | XS (code) |
| **R6** | **Recherche de carte** : champ « Chercher une carte » sur S1 (formulaire GET vers `/cartes?q=…`, marche sans JavaScript) et sur S2 (filtre des lignes par nom, sans casse ni accents, porté dans l'URL par `q`, historique comme les autres vues ; sans JavaScript, S2 montre toutes les cartes). | J5, J13 | PA5 : 3 actions + ≈ 8,4 écrans (max 16,7) → 3 actions + 0,5 écran (360) ; bureau : 3 actions avec Ctrl+F → 3 actions sans raccourci | **fort : restructuration à trancher** (tâche fréquente, nouvelle commande sur l'accueil, nouveau paramètre d'URL §10.8) | Libellé « Chercher une carte » ; bouton (S1) « Chercher » ; ligne d'état S2 « Recherche : « {q} » ({n} cartes). » / « ({n} carte). » suivie du lien « Toutes les cartes » ; vide : « Aucune carte ne correspond à « {q} ». » ; légende du tableau inchangée | `site/src/pages/index.astro`, `site/src/pages/cartes/index.astro`, `site/src/lib/view.ts` (paramètre `q`), `site/src/lib/table.ts`, `site/src/scripts/card-table.ts` + tests ; `site/src/ui/components.css` (`.search`) | M |
| **R7** | Tuiles KPI de S2 : seul le nombre en grand, la suite de la valeur (intervalle, `n`, « des decks face à un adversaire hors segment ») en petit ; de 20 à 44em, 2 × 2 tuiles. Texte inchangé, découpé en deux `span`. | J7, J9 | PA7 : tuiles 336 → 258 px à 360 (−78 px) | faible (director : nuance de U2, D81 (3)) | aucun (même texte, mis en forme) | `site/src/pages/cartes/index.astro`, `site/src/scripts/card-table.ts` (mise à jour des tuiles), `site/src/lib/display.ts` (nombre et reste séparés), `site/src/ui/components.css` | S |
| **R8** | En tête de S3, un tableau « Les trois segments sur 7 j » (lignes = Top 100, 500, 1000 ; colonnes Usage, Delta usage, Écart à la référence, n) : **mêmes cellules** que les tableaux par fenêtre, rien de calculé ; + rangée « Aller à » (R3). | J8, J2, J6 | PA8 : 1,8 écran aller-retour → 0,2 écran (360) ; 1,4 → 0 (bureau) | faible (director ; ajout d'un élément, textes nouveaux) | h2 « Les trois segments sur {SITE_DEFAULT_WINDOW} j, au {D} » ; légende « {carte}, {w} j, par segment » ; en-tête de colonne « Segment » ; ligne sous le tableau « Détail par fenêtre et winrate brut : par fenêtre » (lien) | `site/src/components/CardPage.astro` (+ tests) | S |
| **R9** | Notes « faible confiance », « référence globale » en romain (plus d'italique), même taille `xs` et couleur secondaire. | J9, J14 | PA9 : lecture des colonnes allégée (33 notes sur S3) | **mineur** (ui-designer, après l'ouverture) | aucun | `site/src/styles/global.css` (`.note`) | XS |
| **R10** | B16 : le bouton de thème réserve la largeur du libellé le plus long (les deux libellés dans la même case de grille, l'inactif en `visibility: hidden`, donc hors du nom accessible : vérifié, « Thème clair » / « Thème sombre ») ; marque sans retour à la ligne dès 22,5rem. | J14 | PA13 : décalage de 10 px → 0 ; en-tête 97/97 px à 360–412, 151/151 à 320, 53/53 au bureau (mesuré sur le site réel avec le CSS proposé) | **mineur** (ui-designer, après l'ouverture) | aucun | `site/src/ui/components.css` (`.theme-toggle`, `.brand`) | XS |
| **R11** | Symbole RISING en clair : `--palette-teal-700` `hsl(172 85% 24%)` → `hsl(172 85% 22%)` (`#08685b`). | J14 | — | **mineur** (ui-designer, après l'ouverture) | aucun | `site/src/ui/tokens.css` (deux blocs clairs), `site/src/ui/check-contrast.mjs` | XS |

**Contrastes de R11 (calcul WCAG 2.1, pas d'estimation)** :

| Paire (thème clair) | Actuel `hsl(172 85% 24%)` | Proposé `hsl(172 85% 22%)` | Seuil |
|---|---|---|---|
| RISING / `paper-0` (surface 1) | 5,89:1 | 6,70:1 | 3:1 (graphique) / 4,5:1 (texte) |
| RISING / `paper-150` (surface 2) | 4,95:1 | 5,63:1 | idem |
| RISING / `paper-200` (survol de rangée) | **4,56:1** | **5,19:1** | idem |
| pour mémoire : FALLING `rose-700` / `paper-200` | 5,01:1 | — | |
| pour mémoire : ANOMALY `violet-600` / `paper-200` | 5,40:1 | — | |

Les propositions R1–R8 n'introduisent **aucune couleur** : composants existants (`.link-row`, `.signals li`, `select`, `.btn`, tableaux) ou nouvelles classes sur tokens existants (`.signal-line`, `.search`, `.kpi-rest`) ; les contrastes restent ceux du tableau de `DESIGN_SYSTEM.md` §5 (172 paires, 0 sous le seuil). Le champ de recherche reprend la paire texte / surface 2 et la bordure forte des sélecteurs.

#### Ordre conseillé après l'ouverture
1. R9, R10, R11 (mineurs, design system v1.5, aucun texte).
2. R1, R2 (déjà acceptées sur le principe en D92), R3, R5, R7, R8 (faibles ; textes via la spec v2.11).
3. R4, R6 après décision de l'humain.

## 6. Journal des modifications
| Version | Date | Changement | Raison | Décision liée |
|---------|------|------------|--------|---------------|
| 1 | 2026-11-18 | Création : tâches PA1–PA14 mesurées sur le site réel v1.3 (360 et 1280 px), carte du parcours, inventaire S1–S5 + en-tête, règles, revue L76 (audit A1–A12, propositions R1–R11, maquettes `l76-*`) | Revue du parcours demandée par l'humain, besoins J1–J15 de la spec v2.10 | D90, D92 |
