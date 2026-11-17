# QA finale du site avant ouverture — design system v1.2, deux thèmes (lot L69 ; D75–D83)

- Date : 2026-11-17. Version testée : tête de `ccr-2232bcfa-undmu7`, commit `6718fb3` (DESIGN_SYSTEM.md v1.2, GDD v2.9, L70 « n = » insécable compris). Build fait directement dans `site/` (personne d'autre sur le dépôt). Premier passage L69 interrompu ; cette QA repart de zéro.
- Données : fixture synthétique (`SITE_ALLOW_FIXTURE=1`). Icônes de cartes (`api-assets.clashroyale.com`) bloquées par le proxy de l'environnement : images vides sur les captures, et une erreur console `net::ERR_TUNNEL_CONNECTION_FAILED` qui vient de là, pas du site.
- Outils : Node 22.23.4 ; Playwright 1.63 (global) avec **Chromium 1243 seulement** (`/opt/pw-browsers`) ; Lighthouse 13.6.0 (Chrome 153, `--no-sandbox --headless`) et axe-core 4.14.1 installés dans un dossier temporaire hors dépôt. Serveur : `astro preview` sur `dist/`, arrêté en fin de session.
- Rien n'a été modifié dans `site/`, le GDD ni le design system.
- Captures : `docs/qa/design_system_v1_2/` (8).

## 1. Verdict

**GO pour l'ouverture du 19/11.** Aucun bloquant, aucun majeur.

- Build, 124 tests, `check:dist`, `check-contrast` : verts.
- Lighthouse accessibilité : **100 sur les 7 vues de S1–S5, mobile et bureau, dans les deux thèmes** (28 rapports). axe-core : **0 violation** sur 56 analyses (7 vues × 360/1280 px × sombre/clair × avec/sans JavaScript).
- Tous les défauts de la QA v1.0 sont corrigés dans Chromium, dans les deux thèmes, à 360 et 1280 px : B10, B12, B13, B14, B15, E10, U2, U3, R4, R5.
- M45 (thème) : tous les critères de §10.9 passent. Une seule réserve : à 360 px, la bascule change la hauteur de l'en-tête (→ **B16, mineur**).
- M38–M40 : conformes dans les deux thèmes.
- **Risque signalé (D83 (3)) :** le correctif de B10 repose sur un comportement de défilement vérifié dans Chromium seulement. Firefox et WebKit ne sont pas installés pour Playwright (`Executable doesn't exist at /opt/pw-browsers/firefox-1543/…` et `…/webkit-2359/…`) ; `playwright install` n'a pas été lancé, comme demandé. B10 n'est donc **pas vérifié** dans Firefox ni Safari.

## 2. Build et tests (dans `site/`)

| Commande | Résultat exact |
|---|---|
| `npm ci` | `added 290 packages, and audited 291 packages in 5s` · `13 high severity vulnerabilities` (picomatch, GHSA-fc5q-39xc-vjpf : risque accepté, D82) |
| `npx vitest run` | `Test Files 15 passed (15)` · `Tests 124 passed (124)` |
| `SITE_ALLOW_FIXTURE=1 npm run build` | code 0 · `0 errors` · `0 warnings` · `52 page(s) built` |
| `npm run check:dist` | code 0 · `dist/ : 52 pages contrôlées, aucun tag, mention Supercell partout, stockage limité à « theme » après clic` |
| `node src/ui/check-contrast.mjs` | code 0 · `85 paires (dark), 0 sous le seuil` · `85 paires (light), 0 sous le seuil` · `Total : 0 paire(s) sous le seuil ; valeurs ressemblant à un tag : aucune ; structure des thèmes : conforme (bloc clair = copie @media)` |
| Contrôle du QA : `grep -Eoi '#[0289PYLQGRJCUV]{3,}'` sur `dist/` | 0 résultat (le `#0000` de `components.css` l. 109 n'est que dans un commentaire, retiré par le minifieur) |

## 3. Re-test des défauts de la QA v1.0 (sombre et clair, 360 et 1280 px, Chromium)

Les mesures sont identiques dans les deux thèmes (le thème ne change que des couleurs).

| # | Constat v1.0 | Mesure v1.2 | État |
|---|---|---|---|
| B10 | Focus sous la 1re colonne collante de S2 en Maj+Tab | Tab puis Maj+Tab sur les 11 boutons d'en-tête : largeur masquée **0 px** pour les 10 boutons hors colonne collante, anneau compris (ex. à 360 px : Part héros 0/50, Apparitions 0/88, Delta 0/47, Usage 0/55). Capture `05_b10_s2_clair_360_majtab.png` (focus sur « Apparitions », entier). | ✅ Chromium · ⚠️ Firefox / WebKit non vérifiés (navigateurs absents) |
| B12 | Rayon du `select` passe de 8 à 4 px au focus | 8 px au repos, 8 px au focus clavier ; anneau 3 px, accent (sombre `rgb(249,164,36)`, clair `rgb(163,82,0)`) | ✅ |
| B13 | « Toutes les cartes du … » et « Liste complète : … » à 17 px | 44 px de haut, les deux thèmes, les deux largeurs | ✅ |
| B14 | Débordement de S2 quand le texte est agrandi | À 360 px, racine à 150, 175 et 200 % : **0 px** de débordement sur S1, S2, S3, S4 et S5 (S4 et S5 débordaient aussi à 200 % en v1.0) | ✅ |
| B15 | `404 /favicon.ico` | `favicon.svg` + `favicon.ico` servis (200), `<link rel="icon">` présent ; aucune réponse ≥ 400 du site | ✅ |
| E10 | Écart de S2 coupé à 360 px | Cadre pleine largeur 0–360 px ; Carte 0–100, Usage 100–193, Delta 193–253, **Écart 253–343** : entier, 17 px de marge. S1 (top 10) : Écart 193–283. | ✅ |
| U2 | KPI chiffrés en petit | « Decks du segment », « Winrate moyen… », « Adversaires hors segment » en 24 px ; « Fenêtre » (en mots) en 14 px | ✅ |
| U3 | Colonnes de texte alignées à droite | Historique des signaux de S3 (`.cell-text`, 24 cellules) et « Signal du jour » de S2 (en-tête et cellules) à gauche ; nombres à droite | ✅ |
| R4 (« R ») | Accent et avertissement à 1,27:1 | Recalcul du QA sur les couleurs rendues : sombre avertissement `rgb(252,236,136)` / accent `rgb(249,164,36)` **1,69:1** ; clair avertissement `rgb(87,72,0)` / accent et focus `rgb(163,82,0)` **1,61:1**, / accent de remplissage et de l'en-tête `rgb(249,164,36)` **4,44:1**. Seuil D81 (≥ 1,5) tenu ; teintes aussi nettement différentes (jaune citron / olive contre orangé). | ✅ |
| R5 | « n = » séparé de son nombre | S1 : 17 occurrences, S2 : 1, S3 : 17 (63 nœuds), toutes `n` U+00A0 `=` U+00A0 chiffre ; séparateur de milliers U+202F ; **0 rupture de ligne** dans « n = 5 456 » mesurée par `Range.getClientRects` à 360 et 1280 px. La ligne se coupe encore après « / » (« n = 5 456 / / 53 228 »), ce qui est correct. | ✅ |

## 4. M45 — critères de §10.9 (Chromium)

| Critère | Mesure | |
|---|---|---|
| Thème initial, `localStorage` vide | système sombre → `data-theme="dark"`, bouton « Thème clair » ; système clair → `light`, « Thème sombre » | ✅ |
| Préférence indisponible | `matchMedia` supprimé, puis `matchMedia` qui lève une exception (système clair dans les deux cas) → `dark`, « Thème clair », 0 erreur JavaScript ; la bascule marche | ✅ |
| `theme` stocké | `light` + système sombre → clair ; `dark` + système clair → sombre | ✅ |
| Valeur invalide | `"bleu"` → suit le système (clair / sombre) ; `"LIGHT"` (casse) → ignoré aussi | ✅ |
| Bouton | Sur S1, S2, S2 trié, S2 filtré (`?signal=RISING`), S3, S4, S5 : exactement 1 `<button>` dans l'en-tête, `type="button"`, attributs `type`, `id`, `class` seulement (**pas d'`aria-pressed`, pas d'`aria-label`**) ; `getByRole('button', {name: 'Thème clair', exact: true})` trouve 1 bouton, puis « Thème sombre » après bascule ; le libellé inactif est en `display: none` | ✅ |
| Clic, Entrée, Espace | Sur chaque page : clic → `light`/« Thème sombre »/`localStorage.theme = light` ; Entrée → `dark`/« Thème clair »/`dark` ; Espace → `light`/« Thème sombre »/`light` | ✅ |
| URL, historique, vue | URL (dont `?segment=100&window=7&sort=wr_rel&order=asc`), `history.length`, valeurs des sélecteurs, `scrollLeft` du tableau (200 px) inchangés | ✅ |
| Position de défilement | 1280 px : `scrollY` inchangé. **360 px : l'en-tête passe de 97 à 107 px** en clair ; Chromium compense par l'ancrage de défilement (`scrollY` 600 → 610, l'élément lu reste au même pixel). → **B16** | ⚠️ |
| Persistance | Après clic : rechargement, autre page, nouvel onglet → thème choisi conservé | ✅ |
| Préférence système qui change | Sans choix : suit le système en direct (dark → light). Après un clic : ne suit plus | ✅ |
| Ordre du clavier | 1280 et 360 px, S1–S5 : Aller au contenu, CR Meta Tracker, Accueil, Cartes, Méthode, Mentions, **Thème clair**, puis le contenu. À 360 px le bouton est en haut à droite (x = 216, y = 4) mais reste dernier de l'en-tête. Anneau visible sur chaque arrêt (bouton : 3 px `rgb(249,164,36)`, décalé de 2 px, sur bleu roi : 7,50:1 sombre, 5,20:1 clair). | ✅ |
| `localStorage` en erreur | (a) accès à `window.localStorage` qui lève `SecurityError`, (b) `getItem`/`setItem` qui lèvent (`QuotaExceededError`) ; système clair puis sombre : 0 erreur, thème initial = système, la bascule marche sur S1–S5 (aller-retour), le tri de S2 marche (`?sort=delta&order=desc`) | ✅ |
| Sans JavaScript | Système clair : fond `rgb(244,247,250)`, en-tête `rgb(26,54,147)` ; sombre : `rgb(10,16,31)` / `rgb(19,34,83)` ; `data-theme` absent ; bouton `hidden`, `display: none`, largeur 0, jamais atteint en 8 Tab, 1er arrêt « Aller au contenu » sur S1–S5 ; texte de chaque page identique à la version avec JavaScript, sauf le libellé du bouton. Capture `07_sans_js_clair_s1_1280.png`. | ✅ |
| Sans flash | Script en ligne, 2e enfant de `<head>` (après `<meta charset>`), sans `src`, `defer`, `async` ni `type="module"`. `theme = light` + système sombre : 1 seule mutation de `data-theme` (`null` → `light`), faite quand `document.body` n'existe pas encore ; 1re image peinte (`requestAnimationFrame`) déjà claire. Enregistrement d'écran (CSS retardé de 300 ms) : image vide du navigateur, puis directement le bon thème ; aucune image dans l'autre thème (testé dans les deux sens). | ✅ |
| Stockage | Après S1–S5 sans clic : `localStorage` vide, `sessionStorage` 0, IndexedDB 0, `document.cookie` vide, 0 cookie. Après un clic et S1–S5 : `localStorage` = `[["theme","light"]]` seulement. Hôtes contactés : `localhost`, `api-assets.clashroyale.com` ; 45 images, toutes `referrerpolicy="no-referrer"` ; aucune requête (URL, corps, en-têtes) ne contient le thème. | ✅ |
| Texte S5 « Vie privée » | 3 paragraphes, **identiques au caractère près** au GDD v2.9 dans les deux thèmes (comparaison de chaînes avec le texte extrait du GDD ; guillemets « » U+00AB/U+00BB avec espaces simples, comme dans le GDD) | ✅ |
| Constantes (D79 (3)) | `theme.test.ts` « clé et valeurs écrites en littéral dans les scripts en ligne » vérifie `SITE_THEME_*` contre les littéraux des deux scripts ; il passe. Non vérifié par mutation (le QA ne modifie pas le code). | ✅ |
| Contrastes des deux thèmes | `check-contrast.mjs` : 0 paire sous le seuil, bouton de thème et focus compris ; Lighthouse et axe : 0 échec `color-contrast` | ✅ |

Remarque : l'émulation Chromium `prefers-color-scheme: no-preference` donne le thème clair (avec et sans JavaScript), car Chromium y répond `light`. C'est le comportement décrit par D80 (1) ; le repli sombre ne s'applique que si `matchMedia` est absent ou en erreur.

## 5. M38–M40 dans les deux thèmes

Inventaire des couleurs rendues (styles calculés de tous les éléments et des `::before`/`::after`) sur S1, S2, S3, S4, à 360 et 1280 px, sombre et clair :

| Couleur | Où elle apparaît | |
|---|---|---|
| Accent (sombre : accent = remplissage = focus ; clair : remplissage / en-tête) | lien d'évitement, pastille de marque, soulignement de la page active ; contour de la saison active de S3 (clair : `--color-accent`) ; anneau de focus | ✅ identité, page active, focus seulement |
| Avertissement / erreur | bordure du bandeau « données synthétiques » ; bandeau d'erreur de S2 présent dans le DOM mais `hidden` | ✅ |
| `--signal-rising/falling/anomaly` | `.signal-symbol` (S1, historique de S3) et liseré gauche des cartes de signal de S1 | ✅ |

- **Écart et delta** (S2, 24 lignes, colonnes Delta et Écart) : couleur = `--color-text` dans les deux thèmes, aucun fond propre ; l'intervalle (`.detail`) en texte secondaire. Écart du top 10 de S1 : `--color-text`. `<strong>` des cartes de signal (15) : `--color-text`.
- **Tri** : contenus `::after` limités à « ↕ » (`aria-sort="none"`) et « ↓ » (`descending`) sur la vue par défaut, ↑ après inversion ; couleur du `::after` = couleur du `th` sur les 11 colonnes.
- **Signaux** : « ▲ RISING (monte, 8) », « ▼ FALLING (chute, 5) », « ◆ ANOMALY (rupture d'un jour, 2) » ; S3 : « ▼ FALLING » dans l'historique. Symbole + mot partout.
- Résultat : **conforme** dans les deux thèmes.

## 6. Accessibilité

### 6.1 Lighthouse 13.6.0, catégorie accessibilité

Thème imposé par `localStorage.theme` dans un profil Chromium dédié et `--disable-storage-reset` ; vérifié par une capture Lighthouse de `/cartes` (fond `10,16,30` en sombre, `243,249,249` en clair).

| Page | URL | Sombre mobile | Sombre bureau | Clair mobile | Clair bureau |
|---|---|---|---|---|---|
| S1 | `/` | 100 | 100 | 100 | 100 |
| S2 | `/cartes` | 100 | 100 | 100 | 100 |
| S2 trié | `/cartes?segment=100&sort=wr_rel&order=asc` | 100 | 100 | 100 | 100 |
| S3 | `/cartes/26000007` | 100 | 100 | 100 | 100 |
| S3 saison | `/cartes/26000000/saison/2026-10` | 100 | 100 | 100 | 100 |
| S4 | `/methode` | 100 | 100 | 100 | 100 |
| S5 | `/mentions` | 100 | 100 | 100 | 100 |

`color-contrast` et `target-size` : score 1 sur les 28 rapports.

### 6.2 axe-core 4.14.1 (wcag2a, 2aa, 21a, 21aa, 22aa, best-practice)
0 violation sur 56 analyses : 7 vues × 360/1280 px × sombre/clair × avec JavaScript et sans (scripts retirés du HTML, thème par `@media`).

### 6.3 Divers
Pas de défilement horizontal de page sur les 7 vues, 360 et 1280 px, deux thèmes. À 1280 px le tableau de S2 tient dans son cadre (1182/1182 px, R2 de v1.0 réglé). Étiquettes des courbes : ≈ 14–15 px à 360 px, ≈ 19–20 px à 1280 px (hauteur de boîte, pas taille de police : cohérent avec les 12,4 / 17,0 px du DS §2.3).

## 7. Conformité au design system v1.2

- **Couleurs en dur** hors `tokens.css` dans `site/src` : aucune (seul `#0000` dans un commentaire de `components.css`). `public/favicon.svg` : `#132253` et `#f9a424`, exception documentée au §6.
- **Tailles de police en dur** : `code { font-size: 0.9em }` et `:root { font-size: 100% }`, exceptions connues.
- **Autres valeurs en dur** (U1 de v1.0) : toutes listées au §6 « Complément v1.2 », y compris le pictogramme du bouton de thème (`0.875rem`, `0.4375rem`, `border: 2px`).
- Aucun attribut `style=` ni bloc `<style>` dans les `.astro`.
- Composants : en-tête `header.site` / `.brand` / `nav` / `.theme-toggle` / `.skip` sur chaque page ; bouton de thème conforme à la fiche du §3 (44 px de haut, demi-disque décoratif, libellé = action, `hidden` sans JavaScript, anneau ambre vif). `.panel`, `.btn`, `.btn-primary` marqués « non utilisé » (U4 traité).
- Contrastes : `check-contrast.mjs` 170 paires conformes ; recalcul du QA sur les couleurs rendues pour la distinction accent / avertissement (§3, R4) : identique au script (1,69 et 1,61 / 4,44).
- Le DS §5 cite 28 analyses axe ; cette QA en a fait 56 (avec et sans JavaScript), sans violation.

**Aucun écart au design system** (pas de nouveau U).

## 8. Conformité au GDD v2.9

| Mécanique / critère | Attendu (GDD v2.9) | Constaté | |
|---|---|---|---|
| M38 | aucune couleur sur un écart, un delta hors signal ; tri ↕ ↑ ↓ sans couleur propre ; accent jamais porteur de tendance | §5, deux thèmes | ✅ |
| M39 / M40 | symbole + mot, couleur en renfort | §5 | ✅ |
| M45 (1) thème initial | stocké valide, sinon système ; sombre si sombre ou indisponible | §4 | ✅ |
| M45 (2) sans flash | script en ligne dans `<head>` | §4 | ✅ |
| M45 (3) bouton | un seul, `type="button"`, libellés exacts, pas d'`aria-pressed`, Entrée/Espace, dernier de l'en-tête | §4 | ✅ |
| M45 (3) « sans changer … la position de lecture » | inchangée | 1280 px : inchangée ; 360 px : en-tête +10 px, compensé par Chromium (B16) | ⚠️ |
| M45 (4) mémorisation | `theme` = `light`/`dark`, rien avant clic, `try/catch` | §4 | ✅ |
| M45 (5) sans JavaScript | thème système, bouton ni visible ni atteignable | §4 | ✅ |
| §10.8 Tiers, S5 | un seul stockage, seul hôte tiers les icônes, `no-referrer`, 3 paragraphes exacts | §4 | ✅ |
| §10.9 S2 à 360 px | carte, usage, écart visibles sans défilement, dans les deux thèmes | §3 (E10) | ✅ |

Rien dans le site n'a été trouvé hors GDD.

## 9. Bugs

B11 est attribué par D78 ; la numérotation reprend à B16.

### B16 — À 360 px, la bascule change la hauteur de l'en-tête de 10 px (mineur)
- Étapes : ouvrir `/` (ou toute page) à 360 px en thème sombre, défiler un peu, cliquer « Thème clair ».
- Attendu (M45 (3), §10.9 « Bascule ») : la bascule ne change pas la position de défilement ni la position de lecture.
- Obtenu : en clair, le libellé « Thème sombre » élargit le bouton de 128 à 150 px ; la marque « CR Meta Tracker » passe sur deux lignes et l'en-tête passe de **97 à 107 px**. Tout le contenu descend de 10 px (`scrollHeight` +10). Dans Chromium, l'ancrage de défilement compense (`scrollY` 600 → 610 ; l'élément lu reste au même pixel). Dans un navigateur sans ancrage de défilement, le texte bougerait de 10 px à chaque bascule (non vérifié : pas de WebKit).
- Portée mesurée : 360 px oui ; 390 et 412 px non (une ligne dans les deux thèmes) ; 320 px non (deux lignes dans les deux thèmes, en-tête de 151 px).
- Capture : `06_entete_clair_360_focus_bouton.png` (thème clair, marque sur deux lignes, focus sur le bouton).

### Risque (pas un bug constaté) — B10 hors Chromium
Le correctif de B10 (`scroll-padding-inline` en bande de 2 px, `components.css` l. 248–258) repose sur la façon dont le navigateur fait défiler un élément qui reçoit le focus. Le commentaire du code le dit lui-même. Ce comportement n'a pu être vérifié que dans Chromium (Firefox et WebKit absents de `/opt/pw-browsers`). À vérifier à la main dans Firefox et Safari, si possible avant le 19/11, sinon juste après : `/cartes` à 360 px, Tab jusqu'à « Signal du jour », puis Maj+Tab jusqu'à « Usage ».

## 10. Ergonomie (hors bugs)

- **Lecture des stats en thème clair (avis demandé) : bonne.** Le texte principal est presque noir sur blanc (17,87:1) ; le texte secondaire (winrate brut, intervalles, « faible confiance ») est gris ardoise (8,25:1 sur blanc), bien en retrait sans être pâle ; les zébrures (`row-alt`) sont discrètes mais visibles ; la colonne collante est séparée par un trait. L'en-tête bleu roi garde l'identité ; l'accent ambre ne se voit qu'à la navigation, au focus et sur la saison active, donc il ne parasite pas les chiffres. Le bandeau d'avertissement (bordure olive, fond crème) ne se confond plus avec l'accent. Captures `02_s1_clair_1280.png`, `04_s3_clair_1280.png`.
  - Bémol : les symboles de signal en clair passent tout juste (RISING sur `row-hover` 4,57:1). C'est conforme, sans marge.
  - Bémol : dans les tableaux de S3, les notes en italique sur 2–3 lignes (« faible confiance, référence globale ») alourdissent la lecture des colonnes Écart et Winrate brut. C'est le même constat dans les deux thèmes.
- **Tuiles KPI à 360 px (effet de U2).** « 60,0 % des decks face à un adversaire hors segment » en 24 px gras prend 3 lignes. Avec la référence sur 2 lignes, les 4 tuiles poussent le tableau de S2 sous la ligne de flottaison à 360 × 740 (capture `03_s2_clair_360.png`). À voir : seul le nombre en grand, avec la phrase en taille normale ?
- **Bouton de thème à 360 px** : il se lit bien et fait 44 px de haut, mais sa largeur variable cause B16. Une largeur fixe (celle du libellé le plus long) éviterait le saut.

## 11. Non vérifié

- Firefox, Safari / WebKit, vrai téléphone : non installés ou non disponibles (voir le risque B10 et B16).
- Lecteur d'écran réel : non testé (arbres d'accessibilité vus par axe et Lighthouse seulement).
- Icônes réelles des cartes : bloquées par le proxy.
- Test des constantes par mutation (changer `SITE_THEME_*` pour voir le test échouer) : non fait, pour ne pas modifier le code ; vérifié en lisant le test.

## 12. Captures (`docs/qa/design_system_v1_2/`)

| Fichier | Contenu |
|---|---|
| `01_s1_sombre_360.png` | S1, sombre, 360 px |
| `02_s1_clair_1280.png` | S1, clair, 1280 px (cartes de signal) |
| `03_s2_clair_360.png` | S2, clair, 360 px (tuiles KPI, en-tête sur 107 px) |
| `04_s3_clair_1280.png` | S3, clair, 1280 px (tableau par fenêtre) |
| `05_b10_s2_clair_360_majtab.png` | B10 corrigé : focus sur « Apparitions » après Maj+Tab, entier |
| `06_entete_clair_360_focus_bouton.png` | B16 : en-tête clair à 360 px, marque sur deux lignes, focus sur le bouton |
| `07_sans_js_clair_s1_1280.png` | Sans JavaScript, système clair : thème clair, pas de bouton |
| `08_s2_sombre_1280.png` | S2, sombre, 1280 px |
