# QA — Design system v1.0 du site (lot L61, décisions D75, D76)

- Date : 2026-11-17 · design system testé : `6b8b0a0` (DESIGN_SYSTEM.md v1.0, `tokens.css`, `components.css`, `check-contrast.mjs`, `global.css`).
- Build testé : tête de branche `731dd51` (CSS du site identique à `6b8b0a0` ; seuls `config.ts`, `chart.ts` et leurs tests ont changé, lot L62 / B9, non compté ici). Le build a été fait dans une copie de travail isolée (`git worktree`), parce que `site/dist/` a été reconstruit par un autre agent pendant la session.
- **Arrivé pendant la QA, non testé :** le design system v1.1 (`77e2de3`, L63 : thème clair, bouton de bascule) et la spec v2.9 (`ca03bf7`). Une simple relecture de la tête `ca03bf7`, sans nouveau test, montre que les causes de B10 (1re colonne collante sans `scroll-padding`), B12 (`:focus-visible { border-radius }`), B13 (lien « Toutes les cartes du … ») et B14 (`dl.kpis` en `1fr 1fr`) sont toujours dans le code. Le thème clair est à vérifier dans une QA à part.
- Comparaison avant/après : build de `b53ab7e` (juste avant L60) servi à côté, pour séparer régressions et défauts anciens.
- Données : fixture synthétique `collect` (`SITE_ALLOW_FIXTURE=1`). Les icônes (`api-assets.clashroyale.com`) ne se chargent pas dans cet environnement (proxy) : images vides sur les captures, sans effet sur les contrôles.
- Outils : Node 22.23.4, Playwright 1.63 avec Chromium 1243 préinstallé (`/opt/pw-browsers`), Lighthouse 13.6.0 (Chrome 153), axe-core 4.14.1, installés dans un dossier temporaire hors dépôt.
- Rien n'a été modifié dans `site/`, le GDD ni le design system. Serveurs locaux arrêtés en fin de session.
- Captures retenues : `docs/qa/design_system_v1/`.

## 1. Résumé

**Verdict : conforme, avec réserves. Rien ne bloque l'ouverture du 19/11.**

- Build, tests, `check:dist` et `check-contrast` : verts.
- Lighthouse accessibilité : **100 sur toutes les pages**, à 360 px (mobile) et au bureau. axe-core : 0 violation (14 vues).
- GDD §10 (M38–M40) : **conforme**. Aucune couleur sur un écart, un delta ou un winrate. L'accent ne sert qu'à l'identité, à la page active, à la saison active, au focus et au lien d'évitement. ↕ ↑ ↓ prennent la couleur de l'en-tête. Chaque signal a un symbole et un mot.
- Pas de défilement horizontal de page à 320, 360, 768, 1024, 1280 et 1920 px, sur S1–S5.
- Aucune couleur ni taille de police codée en dur hors `tokens.css`, à part les exceptions du §6.
- **1 bug majeur** (B10 : focus caché sous la 1re colonne collante de S2 avec Maj+Tab, défaut ancien), **4 mineurs** (B12–B15), **1 écart au GDD** (E10, ancien), **5 écarts au design system** (U1–U5).
- Numérotation : B11 est déjà pris par D78, donc les bugs de ce rapport sont B10, puis B12 et suivants.

## 2. Build et tests

| Commande (dans `site/`) | Résultat exact |
|---|---|
| `npm ci` | `added 290 packages, and audited 291 packages in 5s` · `13 high severity vulnerabilities` (toutes `picomatch` ReDoS, GHSA-fc5q-39xc-vjpf, dépendance d'outillage ; hors périmètre du DS, voir §8) |
| `npx vitest run` | `Test Files 12 passed (12)` · `Tests 91 passed (91)` (83 à `6b8b0a0`, 91 à `731dd51` avec les tests L62) |
| `SITE_ALLOW_FIXTURE=1 npm run build` | code 0 · `0 errors, 0 warnings` · `52 page(s) built` |
| `npm run check:dist` | `dist/ : 52 pages contrôlées, aucun tag, mention Supercell partout` |
| `node src/ui/check-contrast.mjs` | code 0 · `74 paires, 0 sous le seuil ; valeurs ressemblant à un tag : aucune` |
| Contrôle du QA : `grep -Eoi '#[0289PYLQGRJCUV]{3,}'` sur `dist/` | 0 résultat, avec ou sans tenir compte de la casse ; les 29 hexadécimaux du CSS minifié sont tous issus de `tokens.css` |

## 3. Accessibilité

### 3.1 Lighthouse 13.6.0, catégorie accessibilité (Chromium préinstallé)

| Page | URL | Mobile (360 px) | Bureau |
|---|---|---|---|
| S1 | `/` | 100 | 100 |
| S2 | `/cartes` | 100 | 100 |
| S2 trié | `/cartes?segment=100&sort=wr_rel&order=asc` | 100 | 100 |
| S3 | `/cartes/26000007` (avec historique de signaux) | 100 | 100 |
| S3 saison | `/cartes/26000000/saison/2026-10` | 100 | 100 |
| S4 | `/methode` | 100 | 100 |
| S5 | `/mentions` | 100 | 100 |

Les audits `color-contrast`, `target-size` et `link-name` ont tourné (mode `binary`) et passent sur chaque page. Le score reste à 100, comme dans `SITE_V1.md`. Un premier passage sur `site/dist` à `6b8b0a0` (S3 = `/cartes/26000000`) donnait aussi 100 partout.

### 3.2 axe-core 4.14.1 (WCAG 2.0/2.1/2.2 A et AA et bonnes pratiques)
0 violation sur les 7 vues ci-dessus, à 360 et à 1280 px.

### 3.3 Clavier et focus
- Ordre de tabulation = ordre du DOM sur S1–S5 : lien d'évitement, marque, 4 liens de navigation, contenu, pied de page.
- Anneau de focus présent sur chaque élément atteint au clavier : 3 px plein, décalé de 2 px, couleur accent `rgb(249,164,36)`. Sur le lien d'évitement (fond accent), l'anneau prend la couleur du texte. Contraste de l'anneau : de 6,60 à 9,36:1 (calcul du QA, identique au tableau du DS).
- Tri de S2 au clavier : Entrée sur « Delta » donne `?sort=delta&order=desc`, `aria-sort="descending"` et ` ↓` ; une deuxième pression donne `order=asc` et ` ↑`.
- En-tête collant de S2 au bureau : cadre limité à 600 px (75vh), en-tête à 1 px du haut du cadre après défilement, 1re colonne à 1 px du bord gauche. À 360 px : `max-height: none`, donc pas de double défilement (conforme au DS §4).
- **Défaut :** le focus peut passer sous la 1re colonne collante → **B10**. L'anneau change la forme du `select` → **B12**.

### 3.4 Cibles tactiles
Liens de navigation, sélecteurs, boutons de tri, liens de carte, `summary`, pastilles de saison et lien « Mentions » : au moins 44 px de haut, à 360 et à 1280 px. Exceptions mesurées : les liens dans une phrase (permis), plus deux liens qui ne sont pas dans une phrase → **B13**.

### 3.5 `prefers-reduced-motion`
Avec `reducedMotion: 'reduce'` : `transition-duration` vaut 0 s sur `a`, `td` et `select` ; aucune animation (`document.getAnimations()` = 0) ; `scroll-behavior: auto`. **Conforme.**

### 3.6 Agrandissement du texte (cas limite)
- Taille de police racine forcée à 130 % à 360 px : pas de débordement.
- À 150 %, 175 % et 200 % : S2 déborde de 19, 81 et 143 px à cause des tuiles KPI → **B14**.
- À 200 %, S4 (431 px) et S5 (405 px, URL du pied de page) débordent aussi, comme avant L60. Avant L60, S2 ne débordait pas, S4 si (465 px).

## 4. Rendu à 360 et 1280 px

| Page | Défilement horizontal de page 360 / 1280 | Erreurs console (hors icônes externes) | Observations |
|---|---|---|---|
| S1 | non / non | `404 /favicon.ico` au 1er chargement (B15) | En-tête sur 2 lignes à 360 px. Cartes de signal en 1 colonne (360 px) puis 3 colonnes (1280 px). Liseré coloré seulement sur les cartes de signal. Tableau top 10 : à 360 px, la colonne « Écart » commence à 258 px et finit à 405 px dans un cadre qui s'arrête à 344 px, donc elle est coupée. |
| S2 | non / non | aucune | Tuiles KPI en 2 × 2 (360 px) et 4 × 1 (1280 px). Tableau de 1 282 px dans un cadre de 326 px à 360 px, et de 1 324 px dans 1 182 px au bureau (les colonnes « Part héros » et « Signal du jour » demandent un défilement à 1280 px). Zébrures, survol et en-tête collant fonctionnent. |
| S3 | non / non | aucune | Pastilles de saison, active bordée d'accent. Courbes : étiquettes de 12,4 px à 360 px et 22,7 px à 1280 px (après L62 ; la taille au bureau est déjà traitée par D78 / L63). Historique à 360 px : « ▼ / FALLING » et « Top / 1000 » passent sur 2 lignes, alignés à droite (U3). |
| S4 | non / non | aucune | `dl.facts` sur 1 colonne à 360 px. Tableau des seuils de 331 px dans un cadre de 326 px à 360 px : la colonne « Valeur » demande 5 px de défilement. |
| S5 | non / non | aucune | Texte sur une colonne ; lien « Mentions » de 44 px. |

Également mesuré : 320, 768, 1024 et 1920 px, sans débordement sur S1–S5. Bandeau d'erreur de S2 (données bloquées) : bordure `--color-error`, fond `--color-error-bg`, texte 14,04:1 ; sélecteurs et 11 boutons de tri désactivés, en texte secondaire.

### 4.1 Tuiles KPI de S2 (question posée)
Valeurs mesurées : « Decks du segment » en 24 px (`--font-size-2xl`), semi-gras ; « Fenêtre », « Winrate moyen d'un deck du segment » et « Adversaires hors segment » en 14 px (`--font-size-sm`), semi-gras. Hauteurs égales par rangée (99 px au bureau ; 119 et 141 px à 360 px).

**Conforme au design system tel qu'il est écrit :**
- §2.3 : `--font-size-2xl` est réservé à « KPI « Decks du segment » », `--font-size-sm` aux « valeurs KPI textuelles » ;
- §3 : la tuile KPI a deux variantes, « valeur chiffrée en grand (`dd[data-fact='decks']`) » et « valeur textuelle ».

Le DS ne définit pas ce qu'est une valeur « textuelle ». Or la tuile « Winrate moyen » contient un chiffre (« 57,2 % [56,8 – 57,6] (n = 52 163) »), comme « Adversaires hors segment » (« 60,0 % des decks… »). C'est donc une question de cohérence interne du DS, pas un écart du code (U2). À 360 px, l'ordre de lecture à l'écran (Decks, Winrate / Fenêtre, Adversaires) n'est pas celui du DOM (Decks, Fenêtre, Winrate, Adversaires), parce que la grille se remplit colonne par colonne (voir §7).

## 5. Conformité au design system (DESIGN_SYSTEM.md v1.0)

### 5.1 Valeurs codées en dur
- **Couleurs :** aucune hors `tokens.css`. Recherche de `#hex`, `rgb(`, `hsl(` et des noms de couleur dans `site/src` (`.css`, `.astro`, `.ts`, `.mjs`) hors `tokens.css` et `check-contrast.mjs` : 0. Aucun attribut `style=`, `fill=`, `stroke=` ni `<style>` dans les `.astro`.
- **Tailles de police :** aucune hors `tokens.css`, à part `code { font-size: 0.9em }` (exception listée au §6) et `:root { font-size: 100% }` (taille de base du navigateur).
- **Couleurs réellement affichées** (styles calculés de chaque nœud de texte, 14 vues) : texte, texte secondaire, lien, texte sur accent (lien d'évitement), et les trois couleurs de signal sur `.signal-symbol` seulement. Aucune autre.

### 5.2 Écarts

| # | Fichier / lieu | Constat | Attendu (DS) |
|---|---|---|---|
| U1 | `site/src/ui/components.css` et `site/src/styles/global.css` | Valeurs de présentation en dur **qui ne sont ni des couleurs ni des tailles de police** et qui ne figurent pas dans les exceptions du §6 : `letter-spacing: 0.01em` (`.brand`, l. 62) et `-0.01em` (`h1`, global l. 23) ; `line-height: 1.75rem` (`.skip`, l. 45) et `1.5rem` (`.badge`, l. 102), au lieu de `--line-height-*` ; `box-shadow: inset 0 0 0 3px …, 0 0 0 2px …` (pastille de marque, l. 68) ; `calc(var(--space-3) - 2px)` (saison active, l. 246 ; le 2 px est l'écart entre `--border-width-strong` et `--border-width`) ; hauteurs `3px`, `2px` et `border-top: 3px dashed` des échantillons de légende (l. 271–274 ; le §6 ne cite que 1.25rem × 0.75rem) ; `padding: 0 0.3em` de `code` (l. 280) ; `text-decoration-thickness: 1px / 2px` (l. 11, 15) ; `box-shadow: 1px 0 0` de la 1re colonne (l. 203). | §1.5 : « Toute valeur visuelle vient d'un token » ; §6 : liste des valeurs restées en dur |
| U2 | DS §2.3 et §3, tuile KPI | Seule « Decks du segment » est une « valeur chiffrée » en grand. « Winrate moyen d'un deck du segment » et « Adversaires hors segment » sont chiffrées mais traitées comme « valeurs textuelles » (14 px). Le DS ne définit pas « textuelle ». Le code applique le DS à la lettre. | Règle de classement chiffrée / textuelle à préciser (au choix du ui-designer) |
| U3 | `components.css` l. 185–186 (`th, td { text-align: right }`) | Toutes les cellules sont alignées à droite, y compris les colonnes de texte : historique des signaux de S3 (« ▼ FALLING », « Top 1000 », fenêtre), « Signal du jour » de S2. À 360 px, ces textes passent sur 2 lignes, à droite. | §3 Tableau de données : « nombres à droite et tabulaires » (rien n'est dit sur le texte) |
| U4 | `components.css` | `.panel`, `.btn` et `.btn-primary` sont au catalogue mais aucune page ne les utilise (le lien d'évitement reprend le style du bouton primaire dans sa propre règle). États non vérifiables en rendu. | §3 Panneau et Bouton |
| U5 | DS §2.3 (`--chart-font-size`) et §4 S3 | Le DS annonce des étiquettes de courbes de ≈ 9,3 px à 360 px et ≈ 17 px au bureau. On mesure 12,4 px et 22,7 px depuis L62. Texte du DS à mettre à jour ; la correction au bureau est déjà prévue (D78, L63). | Valeurs du §2.3 |

Les deux points suivants ont été vérifiés et sont **conformes** :
- `:focus-visible { border-radius }` est bien un token (`--radius-sm`), mais il change le rayon des éléments focalisés : c'est le bug B12, pas une valeur en dur.
- Les durées passent à 0 sous `prefers-reduced-motion` (§2.5).

### 5.3 Composants par page (catalogue §3 et §4)

| Page | Composants prévus | Constat |
|---|---|---|
| En-tête | `header.site`, `.brand`, `nav`, `.skip` | ✅ Bandeau bleu roi, pastille accent, page active en gras + soulignement accent de 3 px, liens de 44 px, 2 lignes à 360 px |
| S1 | bandeaux, `.freshness`, `h1 .subtitle`, `.signal-group` ×3, `.signal-title`, `.signals`, `.badge`, `.controls`, `.table-scroll` | ✅ |
| S2 | `.banner.error`, `.controls`, `dl.kpis` (4 tuiles), note `.small.muted`, `.table-scroll.table-tall`, `th[aria-sort] button` | ✅ (voir U2, B10, B14) |
| S3 | `.card` dans `h1`, `.seasons`, `.charts` / `figure.chart` / `.legend`, `details/summary`, historique avec `.signal-symbol` | ✅ (voir U3) |
| S4 | `dl.facts`, `code`, tableau des seuils | ✅ |
| S5 | `footer.site`, lien « Mentions » de 44 px | ✅ |

### 5.4 Contrastes
- Recalcul indépendant par le QA (formule WCAG 2.x, à partir des hexadécimaux minifiés) de 20 paires, dont 6 absentes de `check-contrast.mjs` : identique au DS au centième près. Exemples : texte/fond 16,75:1 ; texte secondaire/surface 2 7,98:1 ; accent/en-tête 7,50:1 ; contour de contrôle/surface 2 3,82:1 ; lien sur fonds de bandeau 6,60 à 7,44:1 ; texte secondaire sur fond d'avertissement 7,18:1.
- Rendu réel : 0 échec `color-contrast` (Lighthouse et axe, 14 vues).
- Accent contre jaune d'avertissement : **1,27:1** entre eux (teintes 36 et 44). Remarque d'ergonomie, pas une exigence WCAG (voir §7).

## 6. Conformité au GDD §10 (v2.8 ; M38, M39, M40)

| Mécanique | Attendu (GDD v2.8) | Constaté | Conforme |
|---|---|---|---|
| M38 : écart sans couleur | « un écart n'a aucune couleur » | Écarts de S1 (cartes et tableau), S2, S3 et de l'historique : couleur du texte (`<strong>` dans les cartes de signal), aucun fond, aucune couleur de signal ni d'accent | ✅ |
| M38 : delta sans couleur | « un delta sans signal s'affiche en nombre signé, sans couleur » | Colonne « Delta » de S2 et deltas des tableaux de S3 : couleur du texte | ✅ |
| M38 : winrate | secondaire, sans couleur | Winrate brut en texte secondaire (`td.muted`) ; KPI « Winrate moyen » en couleur du texte | ✅ |
| M38 : indicateurs de tri | ↕ ↑ ↓ seulement dans les en-têtes, selon `aria-sort`, « pas de couleur propre (couleur du texte de l'en-tête) » | `::after` en `color: inherit` : couleur du `::after` = couleur du `th` sur les 11 colonnes, triées ou non. L'en-tête trié passe de texte secondaire à texte. Le contenu CSS ne contient pas d'autre flèche que ↕ ↑ ↓. | ✅ |
| M38 : tendance | aucune flèche, couleur ni mot de tendance hors signaux | Couleurs de signal trouvées seulement sur `.signal-symbol` (S1 titres, S3 historique) et sur le liseré gauche des cartes de signal de S1. L'accent n'est utilisé que par le lien d'évitement, la pastille de marque, la navigation active, la saison active et le focus. Le balisage n'a changé que par des attributs `class` en L60, donc les textes et symboles sont ceux contrôlés dans `SITE_V1.md` (t5). | ✅ |
| M38 : couleur d'une courbe d'écart (S3) | aucune couleur sur un écart | La courbe d'écart est tracée en `--chart-series-1` (bleu), couleur fixe quels que soient le signe et la valeur ; elle n'encode donc rien. Constat seulement. | ✅ |
| M39 : RISING / FALLING | couleur seulement en renfort, symbole + mot | S1 : « ▲ RISING (monte, n) », « ▼ FALLING (chute, n) » ; S3 : « ▼ FALLING » dans chaque ligne ; S2 « Signal du jour » : texte sans couleur (D76 (3)) | ✅ |
| M40 : ANOMALY | idem | « ◆ ANOMALY (rupture d'un jour, n) » ; symbole violet + mot | ✅ |
| §10.9 : S2 à 360 px (D59 (4)) | « les colonnes carte, usage et écart à la référence sont visibles sans défilement horizontal » | **Non.** À 360 px, l'écart commence à 330 px et finit à 491 px dans un cadre qui s'arrête à 344 px. → **E10** | ❌ |

**E10 — S2 à 360 px, colonne d'écart coupée (D59 (4)).**
- Constat : colonnes Carte 17–153 px, Usage 153–258, Delta 258–330, Écart 330–491 ; le cadre visible s'arrête à 344 px.
- Défaut ancien : avant L60 (`b53ab7e`), l'écart allait de 348 à 518 px, donc il était entièrement caché. L60 n'a rien aggravé (la 1re colonne est passée de 165 à 136 px).
- Le GDD place la colonne « Delta » avant l'écart, et la 1re colonne collante fait au moins 8.5rem (DS §6). Les deux contraintes ensemble empêchent de tenir le critère à 360 px.
- Le QA constate et ne tranche pas.

## 7. Bugs

Gravités : bloquant / majeur / mineur. B11 est déjà attribué par D78.

### B10 — Focus clavier masqué par la 1re colonne collante des en-têtes de S2 (majeur ; défaut ancien, présent avant L60)
- Étapes : ouvrir `/cartes` à 360 px. Mettre le focus sur le bouton « Signal du jour » (Tab jusqu'au bout des en-têtes), puis Maj+Tab plusieurs fois.
- Attendu : le bouton focalisé et son anneau sont visibles (WCAG 2.2, 2.4.11 « Focus non masqué », niveau AA ; DS §5 « Focus visible »).
- Obtenu : le navigateur fait défiler le bouton au bord gauche du cadre, c'est-à-dire sous la colonne « Carte » collante. Largeur masquée / largeur du bouton :
  - à 360 px : Part évolution 102/102, Apparitions 88/88, Winrate brut 93/93, Delta 47/47 (entièrement cachés), Écart 41/137, Parties 32/119 ;
  - à 1280 px : Usage 55/55 (entièrement caché), Delta 22/47.
- Capture : `design_system_v1/b10_focus_masque_360.png` (focus sur « Apparitions », invisible).
- Même mesure sur le build `b53ab7e` : défaut présent aussi (Usage 61/61 à 1280 px). Ni Lighthouse ni axe ne le détectent.
- En Tab vers l'avant, le bouton est montré au bord droit et reste visible. Les liens de carte du corps sont dans la colonne collante et ne sont pas touchés. L'en-tête collant (bureau) ne masque aucun lien en Maj+Tab : 0 px sur 14 liens mesurés.

### B12 — L'anneau de focus change le rayon des sélecteurs (mineur)
- Étapes : `/cartes`, Tab jusqu'au sélecteur « Segment ».
- Attendu : seul l'anneau apparaît ; la forme du contrôle ne change pas (rayon `--radius-md`, 8 px).
- Obtenu : `:focus-visible { border-radius: var(--radius-sm) }` (`components.css` l. 22) l'emporte sur `select { border-radius: var(--radius-md) }`. Le rayon passe de 8 à 4 px au focus : la bordure du contrôle « saute ». Les pastilles de saison et `.table-scroll` gardent leur rayon (sélecteurs plus spécifiques ou déclarés plus loin). Capture : `design_system_v1/b12_focus_select_1280.png`.

### B13 — Liens hors phrase sous 44 px sur S1 (mineur)
- Étapes : `/`, à 360 ou 1280 px.
- Attendu (DS §5) : cibles ≥ 44 px, sauf les liens dans une phrase.
- Obtenu, liens de 17 px de haut :
  - « Toutes les cartes du Top 1000 », seul dans son paragraphe, sous le tableau des 10 cartes ;
  - « Liste complète : Top 100 (1) · Top 500 (3) · Top 1000 (3) » sous chaque liste de signaux (une liste de liens séparés par « · », pas une phrase).
- Lighthouse `target-size` passe (critère WCAG 2.5.8 à 24 px avec exception d'espacement). L'écart porte sur l'engagement du DS, pas sur le WCAG AA.

### B14 — Les tuiles KPI de S2 font déborder la page quand le texte est agrandi (mineur ; régression L60)
- Étapes : `/cartes` à 360 px, taille de police racine à 150 % (réglage « grande police » du système ou du navigateur).
- Attendu : pas de défilement horizontal de page (DS §1.4 et §5).
- Obtenu : `scrollWidth` vaut 379 px à 150 %, 441 px à 175 % et 503 px à 200 %. Les éléments qui dépassent sont les `dt` et `dd` des tuiles « Winrate moyen… » et « Adversaires hors segment ». `grid-template-columns: 1fr 1fr` a un minimum `auto`, et les libellés en capitales ne se coupent pas.
- Avant L60 (`dl.facts`), la même page ne débordait pas à 200 %.
- 320 px à 100 % (WCAG 1.4.10) : pas de débordement.

### B15 — `favicon.ico` absent : erreur 404 dans la console au premier chargement (mineur ; hors design system, défaut ancien)
- Étapes : ouvrir `/` dans un profil neuf.
- Obtenu : `Failed to load resource: the server responded with a status of 404 (Not Found)` pour `/favicon.ico`. Aucun `<link rel="icon">` dans les pages.

## 8. Retours d'ergonomie et d'équilibrage (hors bugs)
- **R1 — Tableaux sur mobile.** La 1re colonne collante (136 px) prend 42 % des 326 px utiles. Sur S3 elle ne contient que « 1 j », « 3 j »… et laisse voir à peine une colonne et demie de chiffres. Sur S1, l'écart du top 10 est coupé. Ce sont les mêmes causes qu'E10 et que R3 de `SITE_V1.md`.
- **R2 — Tableau de S2 au bureau.** À 1280 px, il fait 1 324 px dans un cadre de 1 182 px : « Part héros » est coupée et « Signal du jour » demande un défilement horizontal, peu visible quand le cadre fait 75vh de haut.
- **R3 — Hiérarchie des KPI.** Le nombre de decks domine (24 px) alors que la référence du segment, qui sert à lire tous les écarts (D56), est en 14 px. À 360 px, son intervalle se coupe en deux lignes (« [56,8 – / 57,6] »). L'ordre visuel 2 × 2 (Decks, Winrate / Fenêtre, Adversaires) ne suit pas l'ordre du DOM (Decks, Fenêtre, Winrate, Adversaires).
- **R4 — Accent et avertissement trop proches.** L'accent orangé (#f9a424) et le jaune d'avertissement (#f5c747) ont un contraste de 1,27:1 entre eux. La bordure du bandeau « données synthétiques », présent sur toutes les pages en prévisualisation, se lit presque comme l'accent « à toucher ».
- **R5 — Retours à la ligne dans les cartes de signal (S1).**
  - « n = » et le nombre se séparent (« n = / 5 456 / 53 228 ») : un espace insécable aiderait.
  - Quand une note « faible confiance » est affichée (`.note` en bloc), la ligne suivante commence par « · winrate brut ».
- **R6 — Hors périmètre.** `npm ci` signale 13 vulnérabilités « high » (`picomatch`, outillage). Il n'y en avait qu'une « moderate » au rapport `SITE_V1.md`.

## 9. Non vérifié
- Rendu sur un vrai téléphone, Safari et Firefox : seul Chromium a été utilisé.
- Icônes de cartes réelles : bloquées par le proxy de l'environnement.
- Thème clair (D77, L63) : pas encore livré.
- Lecteur d'écran réel : non testé ; seuls les arbres d'accessibilité ont été vus par axe et Lighthouse.
