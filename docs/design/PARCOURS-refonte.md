# Exploration — parcours repensé de zéro (refonte du front, test)

> Propriétaire : **ui-designer**. Lot **L89**, décision **D106** : **test sans engagement**. Le site réel et la variante C de l'accueil (D96) restent la référence ; rien n'est appliqué dans `site/`, ni dans `docs/DESIGN_SYSTEM.md`, ni dans `site/src/ui/tokens.css`.
> Version : **0.1 — 2026-11-18**. Base : besoins `J1`–`J15` (GDD v2.12 §10.7 bis), `J16`–`J23` (besoins futurs) et `J17`, `J18`, `J24`–`J31` (`docs/etudes/DECKS.md`, numéros provisoires).
> Artboards : canevas Claude Design **à part** « CR Meta Tracker — refonte (test) », racine `docs/design/canvas-refonte/` (5 écrans, § 7). Données : fixture `site/test/fixtures/collect/snapshots/2026-11-20.json` et `series-2026-11.json` (bandeau « Données synthétiques d'exemple ») ; decks : chiffres illustratifs de l'étude L83, étiquetés.

## 0. Ce que demande l'humain, et ce qui ne bouge pas

« Repenser totalement le parcours de 0 pour le rendre plus agréable, aérien, avec plus de jauges ou d'éléments de dashboard. C'est un test. »

Garde-fous tenus dans toutes les maquettes :
- **M38 / P3** : une jauge d'usage, d'écart ou de couverture a **une seule teinte** (`gauge`, bleu ardoise), jamais vert/rouge ; un écart est toujours dessiné **avec son intervalle** autour d'un 0 marqué ; seules les cartes de signal M39/M40 (et ARCH_* de l'étude decks) portent une couleur, **toujours** avec ▲ ▼ ◆ et le mot RISING / FALLING / ANOMALY.
- **P3** : sur chaque signal, `n = A1 / N1` est **visible sans interaction** (mieux que C) ; l'écart et le winrate brut à **un toucher** (dépliant sur place).
- **P1** : bloc de fraîcheur M42 mot pour mot en tête de chaque page, plus un panneau « Santé des données » construit **uniquement** sur ce que publient le snapshot et la série (fenêtre `days_used / length`, jours valides de la saison et raisons, `day_valid`, `partial_day`, `last_run_at`, `capped_share`).
- **P2** : aucun chiffre absent des fichiers publiés, aucune phrase générée ; la phrase-titre reste celle de M47 (règles fixes).
- Accessibilité : contrastes calculés (§ 6), cibles ≥ 44 px, information jamais par la couleur seule, focus visible sur les deux thèmes, `prefers-reduced-motion` (aucune animation de toute façon), deux thèmes, mobile d'abord. Identité : bleu nuit, en-tête bleu roi, accent jaune orangé réservé à « ce qui est à toucher / page active ». Rien de la charte Supercell.

## 1. Idée directrice

Le site actuel est **un journal** (des listes et des tableaux, très denses) ; la variante C l'a déjà épuré en **une phrase et six lignes**. La refonte propose **un tableau de bord** : chaque page commence par des **tuiles** (comptes, état), puis des **cartes** aérées où chaque chiffre important a sa **jauge neutre** (barre d'usage avec intervalle, point d'écart sur un axe centré sur 0, anneau de complétude), avec le détail à un toucher.

Trois familles de composants, et une règle de couleur par famille :
| Famille | Exemples | Couleur |
|---|---|---|
| **Signal** (M39/M40, ARCH_*) | tuile de comptage, carte de signal, barres avant → après, badge | couleur de signal + symbole + mot |
| **Mesure** (usage, écart, part, couverture) | barre d'usage + intervalle, axe d'écart, barre empilée, anneau de part | `gauge` seule, sur rail `gaugeTrack` |
| **Santé** (fraîcheur, complétude) | anneau « 7/7 jours », coche « jour valide », ligne d'horloge | `gauge` + texte ; `warning` (+ texte) seulement en cas d'anomalie, jamais vert |

## 2. Tâches du visiteur (`PA…`) : avant / après

Avant : **v1.3** = site réel mesuré (L76) ; **C** = variante C mesurée sur maquette (L77). Après : **refonte**, **estimé** sur la disposition des artboards (le type d'artboard interdit le rendu : non mesuré dans Chromium ; marge ± 0,3 écran). Écrans = défilement ÷ hauteur de fenêtre (360/390 × 740 ; bureau 1280 × 800). Positions hors bandeau « Données synthétiques ».

| ID | Tâche | Besoins | v1.3, 360 | C, 360 | **Refonte, 390** | v1.3 bureau | C bureau | **Refonte bureau** |
|---|---|---|---|---|---|---|---|---|
| PA1 | savoir ce qui bouge aujourd'hui | J1, J3, J9 | 0 + 3,5 écrans | 0 + 0,2 (+ 1 toucher par carte pour `n` et delta) | **0 + 0,6** pour les comptes (tuiles) ; 0 + 2,1 pour lire les 6 cartes **avec `n`, avant → après et delta sans toucher** ; écart : + 1 toucher | 0 + 1,1 | 0 + 0 | **0 + 0,8** (tuiles au 1er écran, 6 cartes en 2 colonnes) |
| PA1b | jour d'ouverture | J1, J3 | message faux | R2 | R2 à la place des tuiles (inchangé de C) | idem | idem | idem |
| PA2 | signal précoce | J2 | 7e carte, 1,0 écran | 1re ligne + phrase | tuile « 1 repérée d'abord dans le Top 100 » au 1er écran + badge sur la 1re carte | 3e rangée | 1re ligne | idem, 1er écran |
| PA3 | les chiffres sont-ils à jour et complets | J3 | 0 + 0 (texte) | 0 + 0 | 0 + 0 (texte M42) ; **jauges de santé** à ≈ 3,5 écrans | 0 + 0 | 0 + 0 | **0 + 0, jauges au 1er écran** (colonne droite) |
| PA4 | état du méta d'un segment (cartes les plus jouées) | J4, J10 | 1 + 3,8 | 1 + 1,7 (S2) | 5 cartes à jauges sur l'accueil à ≈ 5 écrans ; ou 1 (onglet Cartes) + 3,1 écrans pour 10 cartes (rangées de ≈ 230 px au lieu de 99) | 1 + 1,3 | 1 + 0,9 | **0 + 1,4** (6 cartes sur l'accueil) ; autre segment : 1 + 0 |
| PA5 | trouver une carte | J5 | 3 + 8,4 | 3 + 0,9 (champ de S1) | **4 actions + 0 écran depuis n'importe quelle page** (onglet Cartes toujours visible, champ en tête) ; 3 + ≈ 3,3 depuis le champ de l'accueil (sous les signaux) | 3 (Ctrl+F) | 3 + 0 | 3 + 0 (champ dans l'en-tête de page) |
| PA6 | historique d'une carte | J6 | PA5 + 2,0 | PA5 + 1 (« Aller à ») | PA5 + ≈ 1,5 (non dessiné à 390) | PA5 + 1,4 | PA5 + 1 | **PA5 + 1,2** (courbe sous les 3 tuiles) |
| PA7 | comparer les cartes d'un segment | J7, J13 | 4 actions, 1re rangée à 908 px | 4, inchangé | 3 actions (puces segment / fenêtre, tri) ; 1re carte à ≈ 1,5 écran (les tuiles KPI 2 × 2 passent avant) | 4 | 4 | 3 (tableau à jauges, non dessiné au bureau) |
| PA8 | une carte entre segments | J8 | 1,8 écran, jamais ensemble | 0 + 0,2 (tableau) | 0 + ≈ 0,9 (3 tuiles empilées) | 1,4 | 0 | **0 + 0,5, trois tuiles côte à côte, même échelle** |
| PA9 | fiabilité sur place | J9, J10 | 0 | 1 toucher (dépliant) | `n` 0 ; écart et intervalle 1 toucher ; « faible confiance » = texte + intervalle **en pointillés** | 0 | 1 | idem |
| PA10 | méthode | J11 | 1 | 1 | 1 (onglet) | 1 | 1 | 1 |
| PA11 | mentions, vie privée | J12 | 1 | 1 | **pied de page seulement : ≈ 6 écrans** (Mentions sort de la barre d'onglets) | 1 | 1 | 1 |
| PA12 | partager la vue | J13 | 0 | 0 | 0 (puces = liens GET) | 0 | 0 | 0 |
| PA13 | changer de thème | J14 | 1 | 1 | 1 | 1 | 1 | 1 |
| PA14 | savoir quand revenir | J15 | impossible | 0 (R1) | 0 (M42 + ligne d'horloge du panneau santé) | — | 0 | 0 |
| **PA15** (nouv.) | voir les archétypes qui bougent | J17, J26 | — | — (v0.3b : à définir) | 0 + ≈ 6 (bloc « Archétypes du jour », bas de l'accueil) ; 1 (onglet Archétypes) + 0,9 | — | — | 0 + 1,5 ; 1 + 0,3 |
| **PA16** (nouv.) | comprendre un archétype et sa place dans le segment | J24, J25, J27 | — | — | 1 (onglet) + 1 (carte d'archétype) | — | — | 1 + 0 (jauge de couverture au 1er écran) puis 1 |

**Nombres affichés sur l'accueil** (même règle que L77 : chiffres visibles de `main`, dépliants fermés exclus) : v1.3 **355**, C **44**, B 76, **refonte 166** (bureau) / **162** (390). La refonte est plus aérée que v1.3 et que L76, **mais deux à quatre fois plus chargée en chiffres que C** : elle rend visibles `n`, l'avant → après et l'état des données, ce que C met derrière un toucher.

## 3. Carte du parcours (refonte)

```
                ┌──────────── barre d'onglets (téléphone, toujours visible) / en-tête (bureau) ────────────┐
                │  Aujourd'hui        Cartes            Archétypes (v0.3b)      Méthode     [Mentions : en-tête bureau, pied mobile]
                ▼
R1 Aujourd'hui ─┬─ tuiles ▲ ▼ ◆ « Top 100 d'abord » ─→ ancres vers les cartes de signal
                ├─ cartes de signal (n visible) ─ dépliant « Écart, intervalle et segments » ─→ R3 Fiche carte
                ├─ Santé des données (anneaux) ─→ R5 Méthode § collecte
                ├─ Le segment en un coup d'œil (puces Top 100/500/1000) ─→ R2 Cartes ?segment=
                ├─ Cartes les plus jouées (barres) ─→ R3 ; « Les 24 cartes » ─→ R2
                ├─ Chercher une carte ─→ R2 ?q=…
                └─ Archétypes du jour (v0.3c) ─→ R4b Archétype ; « Tous » ─→ R4
R2 Cartes ── recherche · puces segment / fenêtre · tri · filtre de signal ─→ R3
R3 Fiche carte ─┬─ signal du jour (avant → après) · 3 segments côte à côte · courbe de saison · par fenêtre
                └─ archétypes qui la jouent (v0.3b) ─→ R4b ; compagnons (v0.3a)
R4 Archétypes ── couverture du segment · signaux d'archétypes · cartes d'archétypes ─→ R4b ─→ R6 Deck (v0.4)
```

## 4. Inventaire des écrans (refonte)

| Écran | Rôle (une phrase) | Tâches | Artboard | Coût d'une refonte | Statut |
|---|---|---|---|---|---|
| R0 Cadre : en-tête, onglets, pied | Marque, 4–5 entrées, thème ; sur téléphone, barre d'onglets fixe en bas. | PA5, PA10, PA11, PA13 | dans chaque artboard | **M** (Layout + CSS + tests d'accessibilité de la nav) | proposé |
| R1 Aujourd'hui `/` | Dire ce qui bouge, avec quelle confiance et dans quel état sont les données, en tuiles puis en cartes. | PA1, PA1b, PA2, PA3, PA4, PA14, PA15 | `Main.dc.html`, `Refonte-Accueil-mobile.dc.html` | **M** (réécriture d'`index.astro`, 110 lignes ; `signals.ts` gardé) | proposé (remplace S1 / variante C) |
| R2 Cartes `/cartes` | Retrouver, classer et filtrer ; liste de cartes à jauges sur téléphone, tableau à jauges au bureau. | PA4, PA5, PA7, PA9, PA12 | `Refonte-Cartes-mobile.dc.html` | **L** (deux rendus, scripts de tri/filtre à adapter, tests de S2 nombreux) | proposé (remplace S2) |
| R3 Fiche carte `/cartes/{id}` | Tout savoir d'une carte : signal, trois segments à la même échelle, courbe, fenêtres, profil, archétypes. | PA6, PA8, PA9 | `Refonte-Carte.dc.html` | **M–L** (`CardPage.astro`, 237 lignes ; `SeriesChart` restylé **S**) | proposé (remplace S3) |
| R4 Archétypes `/archetypes` | Voir comment le segment se répartit entre archétypes et lesquels bougent. | PA15, PA16 | `Refonte-Archetypes.dc.html` (illustratif) | à construire de toute façon (v0.3b) : **M** de plus pour la vue « cartes » | proposé (v0.3b) |
| R4b Archétype, R6 Deck | Pages de détail de l'étude L83, reprises au style tableau de bord. | J24, J25, J29 | non dessinés (voir `Archetype.dc.html`, `Deck.dc.html` du canevas principal) | — | idem L83 |
| R5 Méthode, Mentions | Textes ; Méthode gagne une section « Comment la collecte est contrôlée ». | PA10, PA11 | non dessinés | **S** | inchangé + 1 section |

Aucun écran n'est supprimé ; S1 à S5 sont redessinés, R4 arrive avec v0.3b. **C'est une restructuration** (navigation principale, toutes les pages) : à trancher par le director et l'humain.

## 5. Nouveaux composants

| Composant | Rôle | Règle | États |
|---|---|---|---|
| **Tuile de comptage de signal** | « ▲ 4 cartes montent » ; lien vers les cartes | couleur de signal en bordure haute + symbole + mot ; tuile « Top 100 d'abord » neutre, en pointillés | normal, survol (souligné), focus (anneau double), 0 = tuile absente et texte M47 « Aucun signal… » |
| **Carte de signal** | une carte × un type, ligne principale avec `n`, barres avant → après, dépliant | la barre « après » prend la couleur du signal (c'est le signal) ; « avant » en `borderStrong` | normal, ouvert, focus |
| **Barre d'usage** (`hbar`) | usage sur une **échelle fixe affichée** (0–50 % cartes, 0–25 % fiche, 0–10 % archétypes) | une teinte ; intervalle tracé **sous** la barre (trait + butées) ; `role="img"` + `aria-label` complet | valeur, « volume insuffisant (n = …) » = **pas de barre**, texte seul |
| **Axe d'écart** (`forest`) | point + intervalle sur un axe centré sur 0, bornes ± 8 / ± 15 pt écrites | une teinte ; « faible confiance » = intervalle **en pointillés** + texte | valeur, « — » + `n` (pas d'axe) |
| **Anneau** | part ou complétude (7/7 jours, 18/19, part en évolution) | une teinte ; valeur écrite au centre ; libellé à côté | normal ; incomplet = arc partiel + raison écrite |
| **Barre empilée de couverture** | répartition des côtés (archétypes publiés / sous le seuil / hors archétype ; archétypes d'une carte) | segments numérotés 1, 2, 3 reportés dans une légende chiffrée : pas de couleur seule | — |
| **Panneau « Santé des données »** | fraîcheur et complétude en un coup d'œil | jamais vert ; un problème = bandeau `warning` M42 + texte, pas une jauge rouge | normal, retard (bandeau M42), jour invalide (raison) |
| **Puces de vue** (segment, fenêtre, Cartes/Tableau) | remplacent les `select` de S2/S3 | liens GET (`aria-current`), 44 px ; active = fond `s3` + contour accent 2 px + gras | normal, active, focus |
| **Barre d'onglets** (téléphone) | navigation principale fixe en bas, 4 entrées icône + mot | active = repère accent en haut + texte gras | normal, active, focus |
| **Tuile KPI** | chiffre + libellé + contexte (`n`, intervalle) | reprend R7 (L76) | — |

**Tokens nouveaux (proposés, non créés)** : `--color-gauge` (sombre `#93aedb`, clair `#2a55a8`), `--color-gauge-track` (`#26324d` / `#dfe6f0`), `--color-gauge-soft` (bande d'intervalle opaque, `#2e3a52` / `#dde4f1`), `--radius-panel` 16 px, `--radius-tile` 12 px, `--shadow-2` (barre d'onglets), `--space-section` 3 rem. Le reste vient des tokens v1.4.1.

## 6. Contrastes calculés (WCAG 2.x, script `cr.py` sur les valeurs des artboards)

| Paire | Sombre | Clair | Seuil |
|---|---|---|---|
| jauge / panneau `s1` | 7,77 | 7,09 | 3 |
| jauge / tuile `s2` | 6,96 | 5,96 | 3 |
| jauge / rail | 5,66 | 5,64 | 3 |
| courbe / bande d'intervalle | 5,06 | 5,55 | 3 |
| trait 7 j glissants (`text`) / bande | 10,06 | 13,99 | 3 |
| trait d'intervalle (`text`) / `s1` | 15,46 | 17,87 | 3 |
| barre « avant » (`borderStrong`) / `s1` | 4,26 | 5,23 | 3 |
| barre « après » RISING / FALLING / ANOMALY sur rail | 6,50 / 5,32 / 6,03 | 4,70 / 5,15 / 5,53 | 3 |
| badge RISING / FALLING / ANOMALY / `s1` | 8,91 / 7,31 / 8,28 | 5,91 / 6,47 / 6,95 | 4,5 |
| ligne du zéro (`muted`) / `s1` | 8,91 | 8,25 | 3 |
| texte de puce active / `s3` | 11,81 | 13,20 | 4,5 |
| contour accent de puce active / `s3` | 6,60 | 4,12 | 3 |
| repère accent d'onglet actif / `s1` | 8,64 | 5,58 | 3 |
| libellé de tuile KPI (`muted`) / `s2` | 7,98 | 6,94 | 4,5 |
| chiffre de tuile KPI / `s2` | 13,85 | 15,04 | 4,5 |
| lien / `s1` | 8,19 | 8,86 | 4,5 |
| bord de champ / `s2` | 3,82 | 4,40 | 3 |
| lien d'évitement `#0a101f` / `#f9a424` | 9,36 | 9,36 | 4,5 |

Focus : `#f9a424` seul ne fait que 2,03:1 sur fond clair ; les artboards utilisent donc un **anneau double** (contour `#f9a424` 3 px + halo `#0a101f` 6 px), ≥ 3:1 sur les deux thèmes. Limite connue : `gauge` et `rising` se distinguent par la teinte (rapport de luminance 1,15 / 1,20), pas par la clarté ; c'est sans conséquence parce qu'une jauge n'est jamais un signal et qu'un signal a toujours son symbole et son mot, mais un daltonien deutéranope peut les voir proches.

## 7. Artboards (canevas à part, non publié)

Racine `docs/design/canvas-refonte/`, index `project/canvas.json` (`pages` vide, aucun champ `page`). Une rangée, 80 px entre cadres ; note `title1` à y = −230 ; post-it à droite.

| Fichier | x, y | w × h | Contenu |
|---|---|---|---|
| `Main.dc.html` | 0, 0 | 1440 × 2550, `expand: fill` | Aujourd'hui, bureau |
| `Refonte-Accueil-mobile.dc.html` | 1520, 0 | 390 × 5200 | Aujourd'hui, téléphone, barre d'onglets |
| `Refonte-Cartes-mobile.dc.html` | 1990, 0 | 390 × 4100 | Cartes, liste à jauges, Top 1000, 7 j |
| `Refonte-Carte.dc.html` | 2460, 0 | 1440 × 2750, `expand: fill` | Fiche Hog Rider |
| `Refonte-Archetypes.dc.html` | 3980, 0 | 1440 × 2250, `expand: fill` | Archétypes (illustratif) |

Hauteurs **estimées** (pas de rendu) : elles peuvent laisser du fond en bas ou, au pire, couper le pied de page ; à ajuster après une première ouverture dans le canevas.

## 8. Ce qui serait perdu ou moins bien servi

1. **La sobriété de C** : l'accueil repasse de 44 à ≈ 165 nombres et de 2,0 à ≈ 7 écrans de haut à 390 px. L'humain avait jugé l'accueil v1.3 « tellement surchargé » : la refonte est aérée (espaces, cartes) mais **longue** sur téléphone.
2. **J4 / J7 sur téléphone** : une carte-rangée de liste mesure ≈ 230 px contre 99 px pour une rangée du tableau S2 : 10 cartes = 3,1 écrans au lieu de 1,7. Comparer 24 (puis ≈ 125) cartes à l'œil devient plus lent ; le tableau reste nécessaire au bureau.
3. **J12 sur téléphone** : Mentions quitte la navigation principale (barre de 4 onglets) pour le pied de page. Cela **contredit la lettre de D105** (« pas de remplacement de Mentions ») : à trancher ; option : 5e onglet « Plus ».
4. **Textes exacts** : « Ce qui bouge dans le méta », « Aujourd'hui », « Santé des données », « Le segment en un coup d'œil », libellés des anneaux, « Côtés plafonnés… », puces à la place des `select` : tous **nouveaux**, à faire passer par la spec (game-designer) ; les tests textuels de S1–S3 seraient à migrer.
5. **Sans JavaScript** : intact (liens GET, `details`) ; mais les jauges SVG doublent le texte, et les lecteurs d'écran entendront chaque `aria-label` de jauge en plus du chiffre : à régler (`aria-hidden` sur la jauge quand le chiffre est juste à côté).
6. **Coût de maintenance** : chaque nouvelle grandeur demandera une jauge, une échelle et un libellé ; les échelles fixes (0–50 %, ± 8 pt) devront être tirées de règles écrites, sinon elles deviendront un choix éditorial.

## 9. Coût estimé d'une refonte complète

Ce qui se garde **tel quel** : `site/src/lib` entier (`data`, `display`, `format`, `freshness`, `signals`, `sort`, `table`, `view`, `cardseries`, `chart`, `method`, `legal` : ≈ 1 100 lignes et leurs tests), la génération des snapshots et séries (aucune donnée nouvelle n'est nécessaire), `tokens.css` (+ 3 couleurs, 2 rayons, 1 ombre, 1 espacement), `check-contrast.mjs` (+ 10 paires), `theme.ts`. Ce qui se **réécrit** : `components.css` (434 lignes, ≈ 70 %), `Layout`/en-tête (+ barre d'onglets), `index.astro`, `cartes/index.astro` (+ vue liste), `CardPage.astro`, `Freshness.astro` (+ panneau santé), `SignalList.astro`.

| Bloc | Taille |
|---|---|
| Spec : textes exacts nouveaux, règles d'échelle des jauges, nav (game-designer) | M |
| R0 cadre + onglets | M |
| R1 Aujourd'hui | M |
| R2 Cartes (liste mobile + tableau à jauges) | L |
| R3 Fiche carte | M–L |
| R5 Méthode (section collecte) | S |
| Composants CSS + tokens + contrastes | M |
| Migration des tests textuels et QA (deux thèmes, 360/1280, clavier, sans JS) | M–L |
| **Total** | **L** (de l'ordre de 4 à 6 lots, contre 2 pour finir L79/L80 sur la variante C) |

## 10. Risques

- **Relire une jauge comme une tendance** : une barre longue « fait bien », un point d'écart à droite « fait gagnant ». Atténué par une seule teinte, l'intervalle et le 0 marqués, mais le risque M38 est intrinsèque aux jauges ; il faudra un test QA « aucune jauge ne change de couleur selon sa valeur ».
- **Échelles** : une échelle fixe écrase les petites cartes (Zap à 4,9 % sur 0–50 %), une échelle relative au maximum change d'un jour à l'autre et suggère un classement. Proposé : échelles fixes par type de page, écrites dans la spec.
- **Données de santé limitées** : la couverture de la collecte, les passages réussis/attendus et le taux d'erreur API sont dans `quality_daily` mais **non publiés** (Q33 reportée en v0.4). Le panneau santé ne montre donc que la complétude des fenêtres et des jours ; l'enrichir demande un bloc publié (game-architect, game-designer).
- **Double chantier** : refaire le front pendant que L79/L80 (variante C) et v0.3a/b (decks) arrivent fait coder deux fois les mêmes pages.
- **Hauteurs des artboards** non mesurées (rendu interdit).

## 11. Recommandation

**Ne pas refaire le front d'un bloc ; faire une refonte progressive**, en gardant la variante C comme accueil :
1. **Maintenant (avec L79/L80, coût S–M)** : tokens `gauge` / `gauge-track` / `gauge-soft` ; sur la fiche carte, les **trois segments en tuiles côte à côte avec barre d'usage et axe d'écart** (le gain le plus net : PA8 lisible d'un regard, J9/J10 mieux servis) ; le **panneau « Santé des données »** sur l'accueil et la fiche (P1 mieux servi, aucune donnée nouvelle) ; les **puces de vue** à la place des `select`.
2. **Avec v0.3b (coût M)** : page Archétypes **avec** jauge de couverture et cartes d'archétypes ; décider à ce moment la navigation (barre d'onglets sur téléphone ou menu compact, D105) en mesurant 360 px.
3. **Garder** : l'accueil C (une phrase, six lignes, dépliants) — éventuellement complété des **tuiles de comptage** (elles remplacent la phrase-titre sans ajouter de chiffres) — et le **tableau** S2 (jauges dans les cellules au bureau seulement).
4. **Ne pas retenir** : la liste de cartes-rangées sur S2 mobile (trop longue), l'accueil à 165 nombres.

Une refonte totale apporterait surtout de l'air et de la cohérence visuelle ; elle coûte un L, rallonge l'accueil sur téléphone, et le gain fonctionnel (PA8, PA3) s'obtient pour une fraction du coût par ajouts ciblés.
