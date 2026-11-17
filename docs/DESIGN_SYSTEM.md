# Design system — CR Meta Tracker (site v1)

> Propriétaire unique : **ui-designer** (seul à modifier ce fichier, `site/src/ui/tokens.css`, `site/src/ui/components.css` et `site/src/ui/check-contrast.mjs`).
> Garant de son application : **director**.
> Découle de `docs/studio/VISION.md` (P1 données fiables, P3 signal tôt, pas bruit), de `docs/GDD.md` §10 (M38–M40, M42, pages S1–S5) et de `docs/ARCHITECTURE.md` §11.2 (Astro statique, rendu DOM et SVG). Décision : D75 (thème sombre unique, bleu nuit / bleu roi, accent jaune orangé).
> **Version : 1.0 — 2026-11-17**

Emplacement : le site est dans `site/`, donc le design system vit dans `site/src/ui/` (et non `src/ui/`). Les composants sont des **classes CSS** (pas de composants Astro supplémentaires) : le balisage des pages est fixé par la spec et vérifié par les tests, seuls les attributs `class` changent.

| Fichier | Rôle |
|---|---|
| `site/src/ui/tokens.css` | seule source des couleurs, polices, tailles, espacements, rayons, ombres, durées, courbes |
| `site/src/ui/components.css` | composants (classes documentées en §3) |
| `site/src/styles/global.css` | base (reset, titres, utilitaires `.muted`, `.small`, `.note`, `.detail`) et mise en page |
| `site/src/ui/check-contrast.mjs` | calcul des contrastes et contrôle « tag joueur » des valeurs (`node src/ui/check-contrast.mjs` depuis `site/`) |
| `site/src/components/Layout.astro` | importe, dans l'ordre, `tokens.css`, `components.css`, `global.css` |

## 1. Principes

1. **Le chiffre d'abord.** Fond bleu nuit calme, texte presque blanc, chiffres tabulaires alignés à droite : l'œil compare des colonnes, pas des décorations.
2. **La couleur ne dit jamais « ça monte ».** Aucun écart, aucun delta, aucun tri n'est coloré (M38). La couleur de tendance n'existe que sur les signaux RISING / FALLING / ANOMALY, et toujours en renfort d'un symbole (▲ ▼ ◆) et d'un mot.
3. **L'accent jaune orangé désigne ce qui est à soi ou à toucher**, jamais une valeur : marque, page active, saison active, focus clavier, lien d'évitement, bouton primaire.
4. **Sobre et dense, pas tassé.** Surfaces à trois niveaux d'élévation, bordures fines, rayons modérés ; cibles de 44 px, mobile d'abord (360 px) ; un tableau large défile dans son cadre, jamais la page.
5. **Une seule source.** Toute valeur visuelle vient d'un token ; un thème clair (Q31) ne redéfinira que les tokens sémantiques.

## 2. Tokens

Source de vérité : `site/src/ui/tokens.css`. Aucune couleur ni taille de police codée en dur ailleurs (y compris dans `site/src/lib/chart.ts`, qui ne contient que de la géométrie : les courbes sont coloriées par CSS).

### 2.0 Structure et thèmes
- **Primitives** `--palette-*` (bleu nuit `night-*`, bleu roi `royal-*`, neutres `slate-*`, ambre, couleurs de données) : jamais lues par les composants.
- **Sémantiques** `--color-*`, `--signal-*`, `--chart-*`, `--shadow-*` : définies dans `:root, [data-theme='dark']`, avec `color-scheme: dark` (contrôles natifs sombres).
- **Thème clair (Q31, plus tard)** : ajouter un bloc `[data-theme='light']` (ou `@media (prefers-color-scheme: light)`) qui redéfinit uniquement les sémantiques, puis relancer `check-contrast.mjs` sur ce thème.
- **Valeurs en `hsl()`** : le minifieur les réécrit en hexadécimal minuscule ; aucune ne commence par trois caractères de `[0289PYLQGRJCUV]` (contrôle de `dist/`, ARCHITECTURE §11.2, motif `#[0289PYLQGRJCUV]{3,}`). `check-contrast.mjs` le vérifie pour chaque token, en minuscules et en majuscules.

### 2.1 Couleurs sémantiques (thème sombre)
| Token | Valeur | Hex (minifié) | Usage | Contraste sur `--color-bg` |
|---|---|---|---|---|
| `--color-bg` | hsl(222 50% 8%) | #0a101f | fond de page (bleu nuit) | — |
| `--color-surface-1` | hsl(222 44% 12%) | #11192c | panneaux, tableaux, courbes, pied de page (niveau 1) | — |
| `--color-surface-2` | hsl(221 40% 16%) | #182339 | en-têtes de tableau, champs, symbole de signal (niveau 2) | — |
| `--color-surface-3` | hsl(220 38% 21%) | #212f4a | survol de bouton et de champ, badge (niveau 3) | — |
| `--color-surface-brand` | hsl(226 62% 20%) | #132253 | bandeau d'en-tête (bleu roi profond) | — |
| `--color-surface-brand-strong` | hsl(225 60% 26%) | — | filet sous l'en-tête | — |
| `--color-row-alt` | hsl(222 42% 14%) | — | rangée zébrée (paire) | — |
| `--color-row-hover` | hsl(220 40% 19%) | — | rangée survolée | — |
| `--color-border-subtle` | hsl(220 28% 26%) | #303c55 | séparateurs décoratifs | (décoratif) |
| `--color-border-strong` | hsl(218 20% 52%) | #6c7e9d | contour des contrôles (select, pastille de saison, badge) | 4,62:1 |
| `--color-text` | hsl(215 45% 95%) | #edf1f8 | texte principal | 16,75:1 |
| `--color-text-muted` | hsl(216 22% 74%) | #aebacb | texte secondaire, winrate brut, notes, en-têtes de tableau | 9,65:1 |
| `--color-text-on-accent` | = `--color-bg` | #0a101f | texte sur l'accent | 9,36:1 sur l'accent |
| `--color-link` | hsl(218 95% 76%) | #88b2fc | liens, `summary` | 8,87:1 |
| `--color-link-hover` | hsl(218 95% 84%) | — | lien survolé | 11,64:1 |
| `--color-accent` | hsl(36 95% 56%) | #f9a424 | identité, navigation active, éléments interactifs (jaune orangé) | 9,36:1 |
| `--color-accent-hover` | hsl(38 96% 66%) | — | survol du bouton primaire | — |
| `--color-focus` | = `--color-accent` | #f9a424 | anneau de focus | 9,36:1 |
| `--color-info` / `--color-info-bg` | hsl(215 85% 66%) / hsl(217 50% 17%) | #5f9cf2 / — | bandeau d'information (`.banner`) | 6,80:1 |
| `--color-warning` / `--color-warning-bg` | hsl(44 90% 62%) / hsl(42 45% 14%) | #f5c747 / — | bandeau d'avertissement (`.banner.warn`) | 11,87:1 |
| `--color-error` / `--color-error-bg` | hsl(355 85% 70%) / hsl(355 40% 16%) | #f4717c / — | bandeau d'erreur (`.banner.error`) | 6,78:1 |

L'avertissement (jaune, teinte 44) est distinct de l'accent (orangé, teinte 36) et n'apparaît que sur des bandeaux dont le texte dit ce qu'il signale.

### 2.2 Couleurs de signaux et de données
| Token | Valeur | Hex | Usage | Contraste sur `--color-surface-1` |
|---|---|---|---|---|
| `--signal-rising` | hsl(170 60% 52%) | #3bceb6 | ▲ RISING : symbole, liseré gauche de la carte de signal | 8,91:1 |
| `--signal-falling` | hsl(340 85% 74%) | #f584aa | ▼ FALLING | 7,31:1 |
| `--signal-anomaly` | hsl(268 85% 80%) | #c9a1f7 | ◆ ANOMALY | 8,28:1 |
| `--chart-bg` | = `--color-surface-1` | | fond des courbes | — |
| `--chart-series-1` | hsl(208 90% 70%) | #6eb7f7 | série principale (usage du jour, écart du jour), points, bande | 8,15:1 |
| `--chart-band-opacity` | 0.24 | | opacité de la bande de Wilson | courbe sur bande 5,00:1 |
| `--chart-series-2` | hsl(195 25% 78%) | #b9ced5 | série secondaire en tirets (usage 7 j glissants) | 10,72:1 |
| `--chart-grid` | = `night-600` | #303c55 | quadrillage (décoratif) | — |
| `--chart-axis` | = `slate-200` | #aebacb | étiquettes d'axes | 8,91:1 |
| `--chart-zero` | = `slate-50` | #edf1f8 | ligne 0 « comme un deck moyen » | 15,46:1 |
| `--chart-marker` | = `slate-200` | #aebacb | repère vertical « reset » (tirets + texte) | 8,91:1 |

Teal / rose / violet plutôt que vert / rouge : les trois restent distinguables en deutéranopie et protanopie, et le symbole + le mot portent l'information de toute façon. Aucune couleur de données n'est l'accent ni une couleur de signal.

### 2.3 Typographie
Pile système `--font-sans` : `system-ui, -apple-system, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif` ; `--font-mono` pour `<code>`. `--font-numeric: tabular-nums` sur tableaux, KPI, signaux, bloc de fraîcheur, courbes.

| Token | Taille | Usage |
|---|---|---|
| `--font-size-xs` | 0.8125rem (13 px) | notes, intervalles, en-têtes de tableau, libellés KPI, badges |
| `--font-size-sm` | 0.875rem (14 px) | texte secondaire, tableaux à 360 px, valeurs KPI textuelles |
| `--font-size-md` | 0.9375rem (15 px) | tableaux au bureau (≥ 48rem) |
| `--font-size-base` | 1rem (16 px) | texte courant, champs |
| `--font-size-lg` | 1.125rem (18 px) | marque, h3 |
| `--font-size-xl` | 1.25rem (20 px) | h2 |
| `--font-size-2xl` | 1.5rem (24 px) | h1 à 360 px, KPI « Decks du segment » |
| `--font-size-3xl` | 1.875rem (30 px) | h1 au bureau |
| `--chart-font-size` / `-sm` | 12 / 11 unités SVG | étiquettes d'axes / « reset » (≈ 9,3 px à 360 px, ≈ 17 px au bureau où le SVG s’agrandit) |

Graisses `--font-weight-regular|medium|semibold|bold` (400/500/600/700) ; interlignes `--line-height-tight` 1.25, `--line-height-base` 1.5 ; `--letter-spacing-caps` 0.04em (libellés KPI en capitales).

### 2.4 Espacements, rayons, bordures, ombres, dimensions
| Token | Valeur |
|---|---|
| `--space-1` … `--space-7` | 0.25 / 0.5 / 0.75 / 1 / 1.5 / 2 / 3 rem |
| `--radius-xs` / `-sm` / `-md` / `-lg` / `-pill` | 2px / 4px / 8px / 12px / 999px |
| `--border-width` / `-strong` / `-banner` | 1px / 3px / 6px |
| `--focus-width` / `--focus-offset` | 3px / 2px |
| `--shadow-1` | 0 1px 2px (ombre bleu nuit, 50 %) — panneaux, tableaux, en-tête |
| `--shadow-2` | 0 4px 16px (45 %) — lien d'évitement |
| `--target-min` | 44px (cible tactile) |
| `--content-max` | 76rem |
| `--icon-card-w/h`, `-lg` | 36×43 px, 48×58 px au bureau |
| `--table-max-h` | 75vh (hauteur du tableau S2 au bureau, pour l'en-tête collant) |
| `--chart-halo-width` | 3px (halo de fond sous le texte des courbes) |

### 2.5 Animation
| Token | Durée | Courbe | Usage |
|---|---|---|---|
| `--duration-fast` | 120 ms | `--ease-standard` cubic-bezier(0.2, 0, 0, 1) | couleur de lien, fond de rangée, bordure de champ et de bouton |
| `--duration-base` | 200 ms | `--ease-out` cubic-bezier(0, 0, 0.2, 1) | réservé (aucun usage en v1) |

Sous `prefers-reduced-motion: reduce`, les deux durées valent 0 ms. Aucune animation ne porte d'information.

## 3. Composants

Tous dans `site/src/ui/components.css`, sauf mention.

| Composant | Classes / sélecteurs | Variantes | États couverts |
|---|---|---|---|
| Lien | `a` | dans le texte ; lien de carte `.card a` (semi-gras, 44 px de haut) | normal, survol (plus clair, soulignement 2 px), focus, actif (couleur texte), visité = normal |
| Focus | `:focus-visible` | anneau accent 3 px décalé de 2 px ; anneau couleur texte sur fond accent | focus clavier |
| Bouton | `.btn`, `.btn-primary` | secondaire (surface 2, contour fort), primaire (accent, texte bleu nuit) | normal, survol, focus, appuyé, désactivé (`:disabled`, `aria-disabled`) |
| Lien d'évitement | `.skip` | bouton primaire, visible au focus | caché, focus |
| En-tête / navigation | `header.site`, `.brand`, `nav a`, `nav a[aria-current='page']` | marque avec pastille accent (pseudo-élément décoratif, original) | normal (texte secondaire), survol (soulignement neutre), focus, actif = page courante (texte, gras, soulignement accent 3 px) |
| Panneau | `.panel` ; appliqué en style à `.table-scroll`, `figure.chart`, `.signals li`, tuiles KPI | — | — |
| Bandeau | `.banner`, `.banner.warn`, `.banner.error`, `[hidden]` | info (bordure bleue), avertissement (jaune), erreur (rouge) ; liseré gauche 6 px | affiché, masqué |
| Badge | `.badge` | neutre (pastille, contour fort) : « Top 100 d'abord » | — |
| Signal | `.signal-rising`, `.signal-falling`, `.signal-anomaly` (posent `--signal-color`), `.signal-symbol`, `.signal-title`, `.signal-group`, `.signals li` | titre de liste avec symbole encadré (S1), carte de signal à liseré coloré (S1), symbole coloré dans l'historique (S3) | — (non interactif) |
| Carte (icône + nom) | `.card`, `.card img`, `.card a` | lien ou texte | lien : comme Lien |
| Sélecteur | `select`, `.controls`, `.controls label` | — | normal, survol, focus, désactivé |
| Tuile KPI | `dl.kpis` (paires `dt`/`dd`, sans balisage ajouté) | valeur chiffrée en grand (`dd[data-fact='decks']`), valeur textuelle | — |
| Liste de faits | `dl.facts` | 1 colonne à 360 px, 2 colonnes au bureau | — |
| Tableau de données | `.table-scroll` (cadre défilant, région focusable), `.table-tall` (hauteur max, en-tête collant au bureau), `table`, `caption`, `thead th` (collant), `tbody th`, `td.muted` | rangées zébrées, 1re colonne collante, nombres à droite et tabulaires | normal, survol de rangée, focus du cadre |
| En-tête triable (S2) | `th[aria-sort] button` | ↕ ↑ ↓ en `::after`, **couleur héritée de l'en-tête** (M38) ; colonne triée en couleur texte | normal (souligné pointillé), survol (souligné plein), focus, actif, désactivé (pendant le chargement) |
| Divulgation | `summary` | — | normal, survol, focus |
| Sélecteur de saison (S3) | `.seasons a`, `[aria-current='page']` | pastilles de 44 px | normal, survol, focus, actif (bordure accent 3 px, gras) |
| Graphique SVG | `figure.chart`, `.charts`, `.chart .grid`, `.axis-label`, `.marker`, `.zero`, `.band`, `.line`, `.line.dashed`, `circle`, `.legend`, `.swatch`, `.sw-*` | série 1 pleine + points + bande ; série 2 en tirets ; ligne 0 ; repère « reset » ; halo de fond sous tout texte | — |
| Code | `code` | — | — |
| Utilitaires (global.css) | `.muted`, `.small`, `.note`, `.detail`, `.freshness`, `h1 .subtitle` | — | — |

**Règles d'usage.**
- Un écart (`wr_rel`), un delta d'usage ou d'écart, un winrate : texte normal (`--color-text`) ou secondaire (`--color-text-muted` pour le winrate brut). Jamais de couleur de signal, jamais l'accent.
- La colonne « Signal du jour » de S2 est du texte (« ▲ RISING »…) produit par `lib/table.ts` : elle reste sans couleur (le symbole et le mot suffisent ; la coloriser demanderait de toucher la logique TypeScript).
- L'accent ne remplit jamais une grande surface hors bouton primaire et lien d'évitement.

## 4. Pages

Toutes les pages : en-tête (marque + navigation), puis `main.wrap` (largeur max 76rem, marges 1rem), bloc de fraîcheur (bandeaux éventuels + `.freshness`), contenu, pied de page (mention Supercell, mention fan, lien Mentions).

### En-tête commun
- **Composants :** `header.site`, `.brand`, `nav`, `.skip`.
- **Disposition :** bandeau bleu roi profond ; marque à gauche, navigation à droite de la marque.
- **360 px :** la marque occupe la 1re ligne, les quatre liens tiennent sur la 2e ; chaque lien fait 44 px de haut.

### S1 — Accueil, méta du jour (`/`)
- **Composants :** bandeaux, `.freshness`, `h1 .subtitle`, trois `.signal-group` (`.signal-title` avec symbole encadré, `.signals` de cartes de signal à liseré coloré, `.badge` « Top 100 d'abord », liens « Top S (n) »), `.controls` + `select`, `.table-scroll` (top cartes : `.card`, nombres à droite, winrate brut en `td.muted`).
- **Disposition (bureau) :** titre ; « Signaux du jour » : chaque liste en grille de cartes (colonnes de 22rem min.) ; « Les 10 cartes les plus jouées » : sélecteur puis tableau dans un panneau.
- **360 px :** cartes de signal en une colonne, lignes de chiffres qui reviennent à la ligne ; tableau dans son cadre défilant (1re colonne collante). Aucun défilement horizontal de page.

### S2 — Tableau des cartes (`/cartes`)
- **Composants :** `.banner.error` (erreur de chargement), `.controls` (deux `select`), `dl.kpis` (4 tuiles : decks, fenêtre, winrate moyen d'un deck, adversaires hors segment), note `.small.muted`, `.table-scroll.table-tall` avec `th[aria-sort] button`.
- **Disposition (bureau) :** sélecteurs côte à côte ; 4 tuiles KPI sur une ligne ; tableau limité à 75vh, en-tête collant en haut du cadre et 1re colonne collante à gauche, rangées zébrées, survol de rangée.
- **360 px :** sélecteurs côte à côte (9rem min.) ; tuiles en 2 × 2 ; tableau sans hauteur maximale (pas de double défilement vertical sur mobile), défilement horizontal dans son cadre, 1re colonne collante.

### S3 — Page d'une carte (`/cartes/{id}`, `/cartes/{id}/saison/{s}`)
- **Composants :** `h1` avec `.card` (icône + nom), `h2` de section, tableaux segment × fenêtre (`.table-scroll`), `.seasons` (pastilles), `.charts` de `figure.chart` (légende `.legend`), `details/summary` + tableau équivalent, historique des signaux (tableau avec `.signal-symbol` coloré + type écrit).
- **Disposition (bureau) :** deux courbes côte à côte par segment (≥ 60rem) ; tableaux pleine largeur.
- **360 px :** courbes empilées, pleine largeur (étiquettes ≈ 9,3 px, halo de fond) ; tableaux défilants dans leur cadre.

### S4 — Méthode (`/methode`)
- **Composants :** titres, listes, `code`, `dl.facts`, tableau des seuils (`.table-scroll`).
- **360 px :** `dl.facts` en une colonne ; `code` peut se couper (`overflow-wrap: anywhere`).

### S5 — Mentions (`/mentions`) et pied de page
- **Composants :** titres, paragraphes, liens ; `footer.site` sur surface 1, texte secondaire, mots forts en couleur texte ; lien « Mentions » de 44 px.
- **360 px :** texte en une colonne.

## 5. Accessibilité

- [x] Contraste du texte ≥ 4,5:1, gros texte et éléments graphiques ≥ 3:1 : **calculé** par `site/src/ui/check-contrast.mjs` (formule WCAG 2.x, résolution des `var()` de `tokens.css`) ; 74 paires, toutes conformes (tableau ci-dessous). axe-core 4 (WCAG 2.0/2.1/2.2 A et AA + bonnes pratiques) à 360 et 1280 px sur S1, S2 (vue par défaut et vue triée), S3, S4, S5 : aucune violation.
- [x] Information jamais portée par la couleur seule : signaux = symbole (▲ ▼ ◆) + type écrit + texte (« monte », « chute », « rupture d'un jour ») ; page active = gras + soulignement ; tri = flèche ; bandeaux = texte explicite ; courbes = plein / tirets / points + légende + tableau équivalent.
- [x] Cibles ≥ 44 px : liens de navigation, liens de carte, sélecteurs, boutons de tri, `summary`, pastilles de saison, lien « Mentions » du pied de page, lien d'évitement. Exceptions admises par WCAG 2.5.8 : liens dans une phrase.
- [x] Focus visible : anneau accent 3 px (≥ 6,6:1 sur toutes les surfaces) ; anneau couleur texte sur le lien d'évitement (fond accent). Navigation au clavier : ordre du DOM, inchangé.
- [x] `prefers-reduced-motion` : durées à 0 ms.
- [x] Pas de défilement horizontal de page à 360 px (mesuré sur S1–S5) ; les tableaux défilent dans `.table-scroll` (région focusable, inchangée).

### Contrastes calculés (sortie de `node src/ui/check-contrast.mjs`)
| Avant-plan | Fond | Contraste | Minimum | Conforme | Usage |
|---|---|---|---|---|---|
| `--color-text` | `--color-bg` | 16.75:1 | 4.5:1 | oui | texte principal |
| `--color-text` | `--color-surface-1` | 15.46:1 | 4.5:1 | oui | texte principal |
| `--color-text` | `--color-surface-2` | 13.85:1 | 4.5:1 | oui | texte principal |
| `--color-text` | `--color-surface-3` | 11.81:1 | 4.5:1 | oui | texte principal |
| `--color-text` | `--color-row-alt` | 14.65:1 | 4.5:1 | oui | texte principal |
| `--color-text` | `--color-row-hover` | 12.64:1 | 4.5:1 | oui | texte principal |
| `--color-text` | `--color-surface-brand` | 13.42:1 | 4.5:1 | oui | texte principal |
| `--color-text` | `--color-info-bg` | 13.36:1 | 4.5:1 | oui | texte principal |
| `--color-text` | `--color-warning-bg` | 12.46:1 | 4.5:1 | oui | texte principal |
| `--color-text` | `--color-error-bg` | 14.04:1 | 4.5:1 | oui | texte principal |
| `--color-text-muted` | `--color-bg` | 9.65:1 | 4.5:1 | oui | texte secondaire, en-têtes de tableau, notes |
| `--color-text-muted` | `--color-surface-1` | 8.91:1 | 4.5:1 | oui | texte secondaire, en-têtes de tableau, notes |
| `--color-text-muted` | `--color-surface-2` | 7.98:1 | 4.5:1 | oui | texte secondaire, en-têtes de tableau, notes |
| `--color-text-muted` | `--color-surface-3` | 6.81:1 | 4.5:1 | oui | texte secondaire, en-têtes de tableau, notes |
| `--color-text-muted` | `--color-row-alt` | 8.44:1 | 4.5:1 | oui | texte secondaire, en-têtes de tableau, notes |
| `--color-text-muted` | `--color-row-hover` | 7.28:1 | 4.5:1 | oui | texte secondaire, en-têtes de tableau, notes |
| `--color-text-muted` | `--color-surface-brand` | 7.74:1 | 4.5:1 | oui | texte secondaire, en-têtes de tableau, notes |
| `--color-link` | `--color-bg` | 8.87:1 | 4.5:1 | oui | lien, summary |
| `--color-link` | `--color-surface-1` | 8.19:1 | 4.5:1 | oui | lien, summary |
| `--color-link` | `--color-surface-2` | 7.34:1 | 4.5:1 | oui | lien, summary |
| `--color-link` | `--color-surface-3` | 6.25:1 | 4.5:1 | oui | lien, summary |
| `--color-link` | `--color-row-alt` | 7.76:1 | 4.5:1 | oui | lien, summary |
| `--color-link` | `--color-row-hover` | 6.69:1 | 4.5:1 | oui | lien, summary |
| `--color-link` | `--color-surface-brand` | 7.11:1 | 4.5:1 | oui | lien, summary |
| `--color-link-hover` | `--color-bg` | 11.64:1 | 4.5:1 | oui | lien survolé |
| `--color-link-hover` | `--color-surface-1` | 10.74:1 | 4.5:1 | oui | lien survolé |
| `--color-link-hover` | `--color-row-hover` | 8.78:1 | 4.5:1 | oui | lien survolé |
| `--color-text-on-accent` | `--color-accent` | 9.36:1 | 4.5:1 | oui | texte sur accent (lien d’évitement, bouton primaire) |
| `--color-text-on-accent` | `--color-accent-hover` | 11.42:1 | 4.5:1 | oui | texte sur accent (lien d’évitement, bouton primaire) |
| `--color-accent` | `--color-bg` | 9.36:1 | 3:1 | oui | accent graphique : soulignement de navigation active, marque, saison active |
| `--color-accent` | `--color-surface-1` | 8.64:1 | 3:1 | oui | accent graphique : soulignement de navigation active, marque, saison active |
| `--color-accent` | `--color-surface-2` | 7.74:1 | 3:1 | oui | accent graphique : soulignement de navigation active, marque, saison active |
| `--color-accent` | `--color-surface-brand` | 7.50:1 | 3:1 | oui | accent graphique : soulignement de navigation active, marque, saison active |
| `--color-accent` | `--color-bg` | 9.36:1 | 4.5:1 | oui | accent comme texte éventuel |
| `--color-accent` | `--color-surface-1` | 8.64:1 | 4.5:1 | oui | accent comme texte éventuel |
| `--color-focus` | `--color-bg` | 9.36:1 | 3:1 | oui | anneau de focus |
| `--color-focus` | `--color-surface-1` | 8.64:1 | 3:1 | oui | anneau de focus |
| `--color-focus` | `--color-surface-2` | 7.74:1 | 3:1 | oui | anneau de focus |
| `--color-focus` | `--color-surface-3` | 6.60:1 | 3:1 | oui | anneau de focus |
| `--color-focus` | `--color-row-alt` | 8.19:1 | 3:1 | oui | anneau de focus |
| `--color-focus` | `--color-row-hover` | 7.06:1 | 3:1 | oui | anneau de focus |
| `--color-focus` | `--color-surface-brand` | 7.50:1 | 3:1 | oui | anneau de focus |
| `--color-border-strong` | `--color-bg` | 4.62:1 | 3:1 | oui | contour des contrôles (select, saison, badge) |
| `--color-border-strong` | `--color-surface-1` | 4.26:1 | 3:1 | oui | contour des contrôles (select, saison, badge) |
| `--color-border-strong` | `--color-surface-2` | 3.82:1 | 3:1 | oui | contour des contrôles (select, saison, badge) |
| `--color-info` | `--color-info-bg` | 5.42:1 | 3:1 | oui | bordure bandeau info |
| `--color-info` | `--color-bg` | 6.80:1 | 3:1 | oui | bordure bandeau info |
| `--color-warning` | `--color-warning-bg` | 8.84:1 | 3:1 | oui | bordure bandeau avertissement |
| `--color-warning` | `--color-bg` | 11.87:1 | 3:1 | oui | bordure bandeau avertissement |
| `--color-error` | `--color-error-bg` | 5.68:1 | 3:1 | oui | bordure bandeau erreur |
| `--color-error` | `--color-bg` | 6.78:1 | 3:1 | oui | bordure bandeau erreur |
| `--signal-rising` | `--color-bg` | 9.66:1 | 4.5:1 | oui | symbole et bordure RISING |
| `--signal-rising` | `--color-surface-1` | 8.91:1 | 4.5:1 | oui | symbole et bordure RISING |
| `--signal-rising` | `--color-surface-2` | 7.99:1 | 4.5:1 | oui | symbole et bordure RISING |
| `--signal-rising` | `--color-row-alt` | 8.45:1 | 4.5:1 | oui | symbole et bordure RISING |
| `--signal-rising` | `--color-row-hover` | 7.29:1 | 4.5:1 | oui | symbole et bordure RISING |
| `--signal-falling` | `--color-bg` | 7.92:1 | 4.5:1 | oui | symbole et bordure FALLING |
| `--signal-falling` | `--color-surface-1` | 7.31:1 | 4.5:1 | oui | symbole et bordure FALLING |
| `--signal-falling` | `--color-surface-2` | 6.55:1 | 4.5:1 | oui | symbole et bordure FALLING |
| `--signal-falling` | `--color-row-alt` | 6.93:1 | 4.5:1 | oui | symbole et bordure FALLING |
| `--signal-falling` | `--color-row-hover` | 5.97:1 | 4.5:1 | oui | symbole et bordure FALLING |
| `--signal-anomaly` | `--color-bg` | 8.97:1 | 4.5:1 | oui | symbole et bordure ANOMALY |
| `--signal-anomaly` | `--color-surface-1` | 8.28:1 | 4.5:1 | oui | symbole et bordure ANOMALY |
| `--signal-anomaly` | `--color-surface-2` | 7.42:1 | 4.5:1 | oui | symbole et bordure ANOMALY |
| `--signal-anomaly` | `--color-row-alt` | 7.84:1 | 4.5:1 | oui | symbole et bordure ANOMALY |
| `--signal-anomaly` | `--color-row-hover` | 6.77:1 | 4.5:1 | oui | symbole et bordure ANOMALY |
| `--chart-series-1` | `--chart-bg` | 8.15:1 | 3:1 | oui | courbe principale, points |
| `--chart-series-2` | `--chart-bg` | 10.72:1 | 3:1 | oui | courbe 7 j (tirets) |
| `--chart-zero` | `--chart-bg` | 15.46:1 | 3:1 | oui | ligne 0 |
| `--chart-axis` | `--chart-bg` | 8.91:1 | 4.5:1 | oui | étiquettes d’axes |
| `--chart-marker` | `--chart-bg` | 8.91:1 | 4.5:1 | oui | repère et texte « reset » |
| (composée) | (composée) | 5.00:1 | 3:1 | oui | courbe principale sur la bande de Wilson |
| (composée) | (composée) | 6.57:1 | 3:1 | oui | courbe 7 j sur la bande de Wilson |
| (composée) | (composée) | 5.46:1 | 4.5:1 | oui | étiquette d’axe sur la bande (cas extrême) |

74 paires, 0 sous le seuil ; valeurs ressemblant à un tag : aucune

## 6. Valeurs restées en dur (dimensions de mise en page, pas des tokens de thème)
- Largeurs de la 1re colonne des tableaux (8.5–11rem, 11–14rem au bureau), largeur min. des cartes de signal (22rem), largeur min. des sélecteurs (9rem), points de rupture (48rem, 60rem), taille de la pastille de marque (0.875rem) et du symbole de signal (1.75rem), échantillons de légende (1.25rem × 0.75rem), épaisseurs de trait SVG (1 à 2.25), tirets SVG (3 3, 6 3), décalage `-999px` du lien d'évitement, `0.9em` de `code`, décalages de soulignement (0.18em, 0.25em).
- Géométrie des courbes dans `site/src/config.ts` (`CHART` : viewBox 400 × 220, marges, rayon des points) : hors du périmètre du design system ; elle fixe la marge gauche qui limite la taille des étiquettes d'axes.

## 7. Journal des modifications
| Version | Date | Changement | Raison | Décision liée |
|---------|------|------------|--------|---------------|
| 1.0 | 2026-11-17 | Création : tokens (thème sombre bleu nuit / bleu roi, accent jaune orangé, signaux, données), composants CSS, maquettes S1–S5, contrôle des contrastes ; application au site (global.css réécrit sur tokens, classes `signal-*`, `kpis`, `table-tall`, `banner error`) | Lot L60, demande de l'humain (ambiance sombre, dashboards) | D75 |
