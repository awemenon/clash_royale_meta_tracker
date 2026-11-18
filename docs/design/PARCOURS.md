# Parcours visiteur et écrans — CR Meta Tracker (site v1)

> Propriétaire unique : **ui-designer** (UX/UI). Les restructurations sont tranchées par le **director** (impact fort : avis de l'humain, D90 (3)).
> Répond aux besoins utilisateur `J1`–`J15` du GDD v2.10 (§10.7 bis). Ici, « joueur » = **visiteur** du site public en lecture seule.
> Version : **1.2 — 2026-11-18** (lot L89, D106 : exploration seulement ; v1.1 : lot L77, D95 ; v1 : lot L76, D90, D92). Design system de référence : v1.4.1 (`docs/DESIGN_SYSTEM.md`).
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
| S1 Accueil, méta du jour `/` | Dire en un coup d'œil ce qui bouge aujourd'hui, avec quelle confiance, et ouvrir sur les cartes et les segments. | PA1, PA1b, PA2, PA3, PA4, (PA5 avec R6) | L77 : `docs/design/screens/l77-s1-a.html`, `l77-s1-b.html`, `l77-s1-c.html` (+ `l77-s1-b-ouverture.html`, `l77-s1-c-ouverture.html`) ; L76 : `l76-s1-accueil.html`, `l76-s1-ouverture.html` | actif ; **refonte proposée** (3 variantes L77, R4 absorbée ; R6 à trancher) : à trancher par l'humain (D95) |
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

### Revue L77 — refonte de l'accueil S1 (« la première page est tellement surchargée ») — 2026-11-18
- **Déclencheur :** retour de l'humain (D95). L76 allégeait S1 de 3,5 à 2,6 écrans à 360 px et de 355 à 297 nombres : pas assez. Objectif : répondre à J1 (« ce qui bouge aujourd'hui, en moins d'une minute ») d'un coup d'œil. R4 (Q35) est absorbée par cette refonte.
- **Besoins concernés :** J1, J2, J3, J4, J5, J9, J15 (et J7 pour les liens vers S2 filtrée).
- **Parcours relu en entier :** S1 → S3 (fiche), S1 → S2 (filtrée ou par segment), navigation « Cartes ». Le détail chiffré d'un signal existe déjà sur S3 (« Signaux des 14 derniers jours », tableau des 3 segments R8) et sur S2 filtrée ; le tableau des cartes les plus jouées d'un segment est exactement S2 dans sa vue par défaut (tri par usage décroissant). L'accueil peut donc ne garder que la réponse à J1 et des portes d'une action.
- **Contraintes tenues dans les trois variantes :** P3 (signaux au-dessus des seuils seulement ; `n` visible en A et B, à une interaction en C) ; M38 (couleur et symbole ▲ ▼ ◆ seulement sur les signaux, aucun delta coloré, aucun ▲▼ ailleurs) ; M39 (une carte et un segment : 7 j sinon 3 j ; « contradictoires » marqué par un badge, la carte apparaît dans les deux types) ; bloc de fraîcheur M42 avec l'heure de mise à jour (R1) en tête ; état « pas encore calculable » (R2, Q32) ; bandeaux de qualité au-dessus du bloc de fraîcheur, inchangés ; mention Supercell du pied de page ; deux thèmes (maquettes `-clair`) ; 360 px d'abord ; cibles de 44 px ; sans JavaScript tout reste lisible (le dépliant de C est un `details`). Aucune couleur nouvelle.
- **Données :** fixture « collecte », `D` = 20/11/2026 : 15 signaux, **12 affichés après la règle M39**, sur **6 couples (carte, type)** : RISING Balloon (Top 100 d'abord), Hog Rider, Goblin Barrel, Tornado ; FALLING Witch ; ANOMALY Goblin Barrel. (L76 plaçait Tornado avant Goblin Barrel : au plus grand |z| après la règle M39, Goblin Barrel, 7,44, passe devant Tornado, 7,16 ; corrigé ici.)

#### Les trois variantes

| Variante | Ce qui reste sur S1 | Ce qui quitte S1, et où | `n` |
|---|---|---|---|
| **A — prudente** (`l77-s1-a.html`) | Structure L76 (fraîcheur, « Aller à », recherche, trois listes, 10 cartes les plus jouées). Chaque signal affiché tient en **une ligne** : carte, segment, fenêtre, delta en points, `n`. | Usage avant → après, `A1`, écart à la référence, winrate brut de chaque signal → S3 (nom de la carte) ou S2 filtrée (« Liste complète »), une action. | visible (`n = N1`, decks de la fenêtre courante) |
| **B — résumé du jour** (`l77-s1-b.html`) | Trois blocs RISING / FALLING / ANOMALY (en colonnes au bureau), **au plus 5 cartes** chacun ; une carte par (carte, type) : la ligne du segment au plus grand \|z\| (segment, fenêtre, delta, `n`), puis « Aussi : » les autres segments du même type ; « Liste complète » par segment ; recherche ; liens « Cartes les plus jouées (7 j) : Top 100 · Top 500 · Top 1000 ». | En plus de A : le tableau des 10 cartes les plus jouées → S2 du segment (vue par défaut, triée par usage), une action ; la rangée « Aller à » disparaît (inutile). | visible pour la ligne principale ; à une action (S3, S2 filtrée) pour les segments « Aussi » |
| **C — épurée** (`l77-s1-c.html`) | Une **phrase-titre par règles fixes** (« ▲ 4 cartes montent, ▼ 1 carte chute et ◆ 1 carte a une rupture d'un jour. »), une phrase de contexte, puis **une ligne par (carte, type)** : symbole, nom, type, segments concernés, badge ; toucher « Chiffres » déplie sur place les lignes complètes de L76 (usage avant → après, delta, `n = A1 / N1`, écart, winrate brut) et un lien vers S3. Encadré « Explorer les cartes » : recherche, liens « Cartes les plus jouées ». | En plus de B : les liens « Liste complète » (seulement si un type dépasse 5 cartes : « Et {k} autres {TYPE} : … ») ; tous les chiffres de signal derrière le dépliant (même page). | **à une interaction** (dépliant, sans quitter la page, sans JavaScript) |

#### Mesures (méthode du §0 ; maquettes mesurées dans Chromium, thème sombre, icônes en repli)

« Nombres » = suites de chiffres du texte visible de `main` (dates, heures, segments compris ; contenu d'un `details` fermé exclu). Avec cette règle la maquette L76 compte 300 nombres (297 dans la revue L76) ; la valeur v1.3 est celle de L76. Hauteur = bas du pied de page (L76 remesurée de la même façon entre parenthèses). Positions des repères marqués `data-m` dans les maquettes.

| Mesure | v1.3 (site réel) | L76 (proposé) | **A** | **B** | **C** |
|---|---|---|---|---|---|
| Nombres affichés sur S1 | 355 | 297 (300) | **197** | **76** | **44** |
| Signaux à l'écran | 15 cartes de signal | 6 cartes, 12 lignes | 12 lignes | 6 cartes | 6 lignes |
| Hauteur de page, 360 × 740 | 5 017 px = 6,8 écrans | ≈ 4 050 px = 5,5 (4 362) | 3 698 px = **5,0** | 2 017 px = **2,7** | 1 460 px = **2,0** |
| Hauteur de page, 1280 × 800 | 3 012 px = 3,8 écrans | ≈ 2 790 px = 3,5 (2 972) | 2 492 px = **3,1** | 1 228 px = **1,5** | 829 px = **1,0** |
| Fin des signaux, 360 / 1280 | 3 297 / 1 674 px | 2 663 / 1 634 px | 1 979 / 1 122 | 1 477 / 918 | **862 / 612** |
| **PA1** lire ce qui bouge, 360 | 0 action + 3,5 écrans | 0 + 2,6 | 0 + **1,7** | 0 + **1,0** | 0 + **0,2** (les chiffres d'une carte : + 1 toucher) |
| **PA1** bureau | 0 + 1,1 (FALLING, ANOMALY hors du 1er écran) | 0 + 1,0, 3 types au 1er écran | 0 + 0,4, 3 types au 1er écran | 0 + 0,1, 3 types au 1er écran | **0 + 0**, tout au 1er écran |
| **PA1b** jour d'ouverture | 0 + 0, message faux | 0 + 0, message juste (R2) | idem L76 | 0 + 0, R2 (page 1 166 px à 360) | 0 + 0, R2 à la place de la phrase-titre (1 192 px) |
| **PA2** signal précoce (Top 100 d'abord), contradictoires | 7e carte, à 1,0 écran ; « contradictoires » absent | 1re carte, 1er écran | 1re ligne de RISING, 1er écran ; badge | 1re carte, 1er écran ; badge | 1re ligne, 1er écran ; badge, + « Dont 1 repérée d'abord dans le Top 100. » dans la phrase |
| **PA4** 10 cartes les plus jouées, 360 | 1 action + 3,8 écrans | 2 + 0 (« Aller à », segment) | 2 + 0 | Top 1000 : 1 (« Cartes ») + 1,7 sur S2 ; autre segment : 1 (lien de S1, à 1,1 écran) + 2,8 | Top 1000 : 1 + 1,7 ; autre : 1 + 2,1 (lien à 0,4 écran) |
| **PA4** bureau | 1 + 1,3 | 2 + 0 | 2 + 0 | 1 + 0,9 ; autre : 1 + 1,1 | 1 + 0,9 (lien au 1er écran) |
| **PA5** trouver une carte, 360 | 3 + ≈ 8,4 écrans | 3 + 0,5 | 3 + 0,5 (champ au 1er écran) | 3 + 1,6 depuis le champ de S1 (à 1,1 écran) ; 3 + 0,5 par « Cartes » (champ de S2, R6) | 3 + 0,9 depuis S1 ; 3 + 0,5 par « Cartes » |
| **PA5** bureau | 3 (avec Ctrl+F) | 3 + 0 | 3 + 0 | 3 + 0,3 | 3 + 0 |

PA4 sur S2 : extrapolé avec les mesures L76 (1re rangée à 972 px à 360 avec R6 et R7, 658 px au bureau ; rangées de 99 / 82 px) : lire 10 rangées = 1,7 écran à 360, 0,9 au bureau.

#### Ce qui est déplacé, et où (une action)
| Élément de S1 v1.3 | A | B | C |
|---|---|---|---|
| Usage avant → après, `A1`, écart à la référence (+ intervalle, « faible confiance »), winrate brut d'un signal | S3 (nom) ou S2 filtrée | S3 ou S2 filtrée | **sur place**, dans le dépliant (1 toucher) ; puis S3 |
| `n` d'un signal | sur la ligne | ligne principale ; segments « Aussi » : S3 / S2 filtrée | dépliant (1 toucher) |
| Liens « Liste complète : Top S (n) » (S2 filtrée) | gardés | gardés | seulement au-delà de 5 cartes ; sinon S2 → filtre de signal |
| 10 cartes les plus jouées (référence du segment, statut de fenêtre, tableau, sélecteur `?segment=`) | gardés | S2 du segment (lien), où référence, statut de fenêtre et tableau existent déjà | idem B |
| Rangée « Aller à » (R3, S1) | gardée | retirée | retirée |

#### Besoins moins bien servis
- **J4** (B, C) : le tableau des cartes les plus jouées n'est plus sur l'accueil : 1 action, puis 1,7 écran de S2 à 360 (contre 2 actions et 0 écran en L76). Mieux que v1.3 en actions, moins bien que L76 en distance.
- **J1, J9** (C) : la magnitude (delta) et `n` ne sont plus lus d'un coup d'œil, mais à un toucher par carte, sur place (6 touchers pour tout lire ici). « Sans quitter l'endroit » reste vrai (dépliant).
- **J1** (A, B) : l'écart à la référence d'un signal passe à une action (S3 ou S2 filtrée).
- **J5** (B) : le champ de recherche de S1 descend à 1,1 écran à 360 ; la route « Cartes » + champ de S2 garde 3 actions + 0,5 écran (si R6 est retenue sur S2).
- **J7** (C) : plus de lien direct vers S2 filtrée par signal tant qu'aucun type ne dépasse 5 cartes ; S2 garde son filtre (+ 1 action).

#### Choix et raison (recommandation)
**Variante C**, avec B comme repli si l'humain veut voir delta et `n` sans toucher.
1. C est la seule qui répond au retour « tellement surchargée » d'un coup d'œil : à 360 px, la phrase-titre et les 6 cartes concernées tiennent presque entières dans le **1er écran** (fin des signaux à 862 px, 0,2 écran) ; au bureau, **toute la page** tient dans un écran ; 44 nombres au lieu de 355 (−88 %), dont 19 dans le bloc de fraîcheur obligatoire.
2. Rien de ce que demande J1 ne quitte la page : tout est dans le dépliant de chaque ligne, sans JavaScript, sans navigation, `n = A1 / N1` compris (P3 : « à une interaction »). J2 est mieux servi que partout ailleurs (badge + phrase).
3. La phrase-titre ne dit que des comptes publiés, avec des règles d'accord fixes (aucune génération par modèle de langue, aucun calcul de tendance nouveau) ; elle donne aussi la bonne place au cas « rien » (« Aucun signal au-dessus des seuils aujourd'hui. », texte exact actuel) et au jour d'ouverture (texte R2).
4. Coûts assumés : J4 à 1 action + 1,7 écran sur S2 (S2 est l'écran fait pour ça) ; la magnitude d'un signal à un toucher.
B garde `n` et le delta visibles, coupe 79 % des nombres et tient en 1,0 écran de signaux à 360 : c'est le bon choix si le principe P3 est lu « `n` toujours visible ». A ne suffit pas (5,0 écrans à 360, encore 197 nombres) : c'est L76 resserrée.

- **Type de changement :** **restructuration à trancher** (contenu de la page d'accueil, tâche quotidienne PA1, PA4 rallongée, paramètre `?segment=` de S1 retiré en B et C) → director puis humain (D95). Aucun écran ajouté ni supprimé ; navigation principale inchangée. Rien n'est appliqué dans `site/` (ouverture du 19/11).

#### Textes exacts nouveaux (à faire passer par la spec v2.11)
Communs : bloc de fraîcheur (M42 + R1), R2, « Aucun signal au-dessus des seuils aujourd'hui », « Top 100 d'abord », « Liste complète : Top {S} ({n}) », mention de fans : inchangés. Badge **« contradictoires »** (mot de M39) désormais affiché sur S1, sur la ligne (A), la carte (B) ou la ligne (C) de chacun des deux signaux.
- **A** : ligne de signal « {segment} · {w} j · {delta} pt · n = {N1} » (fenêtre ANOMALY : « 1 j ») ; compte d'en-tête de liste « ({mot}, {k}) », `k` = signaux affichés après la règle M39 ; rangée « Aller à » : `{k}` idem.
- **B** : en-tête de bloc « ({mot}, {k} cartes) » / « ({mot}, 1 carte) » ; ligne principale « {segment} · {w} j · {delta} pt · n = {N1} » (segment au plus grand \|z\|) ; « Aussi : {Top S}, {Top S} » ; au-delà de 5 cartes : « Et {k} autres cartes dans la liste complète. » ; « Cartes les plus jouées ({SITE_DEFAULT_WINDOW} j) : Top 100 · Top 500 · Top 1000 » (liens `/cartes?segment={S}`) ; titre lu seulement par lecteur d'écran « Explorer les cartes ».
- **C** : phrase-titre = parties non nulles, dans l'ordre RISING, FALLING, ANOMALY, chacune précédée de son symbole, jointes par « , » et « et » avant la dernière, terminée par « . » : « {k} cartes montent » / « 1 carte monte » ; « {k} cartes chutent » / « 1 carte chute » ; « {k} cartes ont une rupture d'un jour » / « 1 carte a une rupture d'un jour » ; `k` = cartes distinctes du type après la règle M39 ; aucune partie → « Aucun signal au-dessus des seuils aujourd'hui. » ; jour invalide → « Pas de signal aujourd'hui : le jour {D} est incomplet. » (avec le bandeau M42) ; aucun type calculable → titre R2 « Pas encore assez de jours pour calculer des signaux. » et ses deux phrases ; certains types seulement calculables → la phrase ne compte que ceux-là, suivie de la phrase R2 des dates limitée aux autres. Phrase de contexte : « Dont {l} repérée d'abord dans le Top 100. » / « Dont {l} repérées d'abord dans le Top 100. » (omise si `l` = 0) ; « Dont {c} avec des signaux contradictoires. » (omise si 0) ; « Tous segments, au-dessus des seuils (voir Méthode). Ouvrez une ligne pour ses chiffres. » Ligne : « {TYPE} · {Top S}, {Top S} » ; commande du dépliant « Chiffres » / « Masquer » ; lien « Fiche de la carte {nom} » ; titre « Explorer les cartes » ; « Cartes les plus jouées (7 j) : … » comme B ; au-delà de 5 cartes d'un type : « Et {k} autres {TYPE} : Top {S} ({n}) · … ».

### Revue L89 — exploration « refonte de zéro » (test, D106) — 2026-11-18
Demande de l'humain : un parcours repensé de zéro, plus aéré, avec jauges et éléments de tableau de bord, **pour évaluer** une refonte complète ; aucune décision. Détail complet (tâches avant / après, carte, inventaire R0–R6, composants, coûts, risques) : `docs/design/PARCOURS-refonte.md` ; artboards sur un canevas à part (`docs/design/canvas-refonte/`).
- **Options** : (1) refonte totale (R0–R5 redessinés, barre d'onglets mobile) ; (2) refonte progressive (jauges et panneau santé ajoutés aux écrans actuels) ; (3) ne rien refaire.
- **Mesure clé** : accueil refonte ≈ 165 nombres contre 44 pour C ; PA1 à 390 px 0 + 0,6 écran pour les comptes (C : 0 + 0,2), mais `n` et avant → après visibles sans toucher ; PA8 au bureau 0 + 0,5 avec trois segments à la même échelle ; PA4 sur téléphone allongée (rangées ≈ 230 px contre 99) ; PA11 sur téléphone : Mentions en pied seulement.
- **Recommandation** : (2) refonte progressive, variante C gardée. **Restructuration** : rien n'est appliqué ; inventaire §3 inchangé.

## 6. Journal des modifications
| Version | Date | Changement | Raison | Décision liée |
|---------|------|------------|--------|---------------|
| 1 | 2026-11-18 | Création : tâches PA1–PA14 mesurées sur le site réel v1.3 (360 et 1280 px), carte du parcours, inventaire S1–S5 + en-tête, règles, revue L76 (audit A1–A12, propositions R1–R11, maquettes `l76-*`) | Revue du parcours demandée par l'humain, besoins J1–J15 de la spec v2.10 | D90, D92 |
| 1.1 | 2026-11-18 | Revue L77 : refonte de S1 en trois variantes (A prudente, B résumé du jour, C épurée), mesures (nombres, hauteur à 360 et 1280 px, PA1, PA1b, PA2, PA4, PA5), éléments déplacés, besoins moins bien servis, textes nouveaux, recommandation C (repli B) ; maquettes `l77-s1-*` ; inventaire S1 mis à jour | Retour de l'humain : accueil trop chargé | D95 |
| 1.2 | 2026-11-18 | Revue L89 : exploration d'une refonte complète du front (test), renvoi vers `PARCOURS-refonte.md` ; aucun écran de l'inventaire modifié | Demande de l'humain, sans engagement | D106 |
