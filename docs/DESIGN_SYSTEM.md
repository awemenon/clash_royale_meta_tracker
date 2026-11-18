# Design system — CR Meta Tracker (site v1)

> Propriétaire unique : **ui-designer** (seul à modifier ce fichier, `site/src/ui/tokens.css`, `site/src/ui/components.css`, `site/src/ui/check-contrast.mjs` et `site/src/scripts/theme.ts`).
> Garant de son application : **director**.
> Découle de `docs/studio/VISION.md` (P1 données fiables, P3 signal tôt, pas bruit), de `docs/GDD.md` §10 (M38–M40, M42, pages S1–S5) et de `docs/ARCHITECTURE.md` §11.2 (Astro statique, rendu DOM et SVG). Décisions : D75 (bleu nuit / bleu roi, accent jaune orangé), D77 et D79 (thème clair, bouton de bascule, M45), D78 (taille des étiquettes de courbes), D81 (corrections après la QA L61 : focus, cibles, texte agrandi, colonnes de S2 à 360 px, favicon, accent ≠ avertissement), D86 (2) (repli d'icône de carte).
> **Version : 1.4.1 — 2026-11-18**
> Parcours visiteur (tâches `PA…`, inventaire des écrans, revues) : `docs/design/PARCOURS.md`.

Emplacement : le site est dans `site/`, donc le design system vit dans `site/src/ui/` (et non `src/ui/`). Les composants sont des **classes CSS** (pas de composants Astro supplémentaires) : le balisage des pages est fixé par la spec et vérifié par les tests, seuls les attributs `class` changent.

| Fichier | Rôle |
|---|---|
| `site/src/ui/tokens.css` | seule source des couleurs, polices, tailles, espacements, rayons, ombres, durées, courbes |
| `site/src/ui/components.css` | composants (classes documentées en §3) |
| `site/src/styles/global.css` | base (reset, titres, utilitaires `.muted`, `.small`, `.note`, `.detail`) et mise en page |
| `site/src/ui/check-contrast.mjs` | calcul des contrastes **des deux thèmes**, égalité du bloc clair et de sa copie sans JavaScript, contrôle « tag joueur » des valeurs (`node src/ui/check-contrast.mjs` depuis `site/`, option `--theme=dark|light`) |
| `site/src/scripts/theme.ts` (+ `theme.test.ts`) | choix du thème (`resolveTheme`, fonction pure) et les deux scripts en ligne de `Layout.astro` (M45) |
| `site/src/components/Layout.astro` | importe, dans l'ordre, `tokens.css`, `components.css`, `global.css` ; script en ligne du `<head>` ; bouton de thème de l'en-tête ; lien `<link rel="icon">` |
| `site/public/favicon.svg`, `site/public/favicon.ico` | icône du site (§3 « Icône du site ») ; le `.ico` (PNG 16, 32, 48 px) est rendu depuis le SVG, pour les clients qui demandent `/favicon.ico` sans lire le lien |

## 1. Principes

1. **Le chiffre d'abord.** Fond bleu nuit calme, texte presque blanc, chiffres tabulaires alignés à droite : l'œil compare des colonnes, pas des décorations.
2. **La couleur ne dit jamais « ça monte ».** Aucun écart, aucun delta, aucun tri n'est coloré (M38). La couleur de tendance n'existe que sur les signaux RISING / FALLING / ANOMALY, et toujours en renfort d'un symbole (▲ ▼ ◆) et d'un mot.
3. **L'accent jaune orangé désigne ce qui est à soi ou à toucher**, jamais une valeur : marque, page active, saison active, focus clavier, lien d'évitement, bouton primaire.
4. **Sobre et dense, pas tassé.** Surfaces à trois niveaux d'élévation, bordures fines, rayons modérés ; cibles de 44 px, mobile d'abord (360 px) ; un tableau large défile dans son cadre, jamais la page.
5. **Une seule source, deux thèmes.** Toute valeur visuelle vient d'un token ; le thème clair ne redéfinit que les tokens sémantiques. Il garde l'identité : en-tête bleu roi, liens bleu roi, accent jaune orangé (vif en fond, ambre foncé pour les traits et le focus sur fond clair).

## 2. Tokens

Source de vérité : `site/src/ui/tokens.css`. Aucune couleur ni taille de police codée en dur ailleurs (y compris dans `site/src/lib/chart.ts`, qui ne contient que de la géométrie : les courbes sont coloriées par CSS).

### 2.0 Structure et thèmes
- **Primitives** `--palette-*` (bleu nuit `night-*`, bleu roi `royal-*`, neutres `slate-*`, ambre, couleurs de données) : jamais lues par les composants.
- **Sémantiques** `--color-*`, `--signal-*`, `--chart-*`, `--shadow-*`, définies par thème avec `color-scheme` (contrôles natifs, barres de défilement) :
  - **sombre** : `:root, [data-theme='dark']`, `color-scheme: dark` — défaut ;
  - **clair** : `[data-theme='light']`, `color-scheme: light` ;
  - **clair sans JavaScript** : copie exacte du bloc clair dans `@media (prefers-color-scheme: light) { :root:not([data-theme='dark']) { … } }` ; `check-contrast.mjs` échoue si les deux blocs diffèrent.
- **Choix du thème (M45, D77, D79)** : un script en ligne, 1er élément du `<head>` après `<meta charset>`, pose `data-theme` sur `<html>` avant le rendu (aucun flash) : valeur `localStorage['theme']` si elle vaut `light` ou `dark` (toute autre valeur = absence), sinon `prefers-color-scheme: light` → clair, sinon sombre. Lectures et écritures sous `try/catch`. Règle unique, `resolveTheme` (`site/src/scripts/theme.ts`), testée avec les deux scripts par `theme.test.ts`, qui vérifie aussi que les littéraux `theme`, `light`, `dark` correspondent à `SITE_THEME_STORAGE_KEY`, `SITE_THEME_VALUES`, `SITE_THEME_DEFAULT` (`config.ts`). Tant que le visiteur n'a rien choisi, le thème suit les changements de la préférence système.
- **Valeurs en `hsl()`** : le minifieur les réécrit en hexadécimal minuscule ; aucune ne commence par trois caractères de `[0289PYLQGRJCUV]` (contrôle de `dist/`, ARCHITECTURE §11.2, motif `#[0289PYLQGRJCUV]{3,}`). `check-contrast.mjs` le vérifie pour chaque token, en minuscules et en majuscules.

### 2.1 Couleurs sémantiques — thème sombre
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
| `--color-accent-fill` | = `amber-400` | #f9a424 | fond sous `--color-text-on-accent` (bouton primaire, lien d'évitement) | 9,36:1 |
| `--color-accent-hover` | hsl(38 96% 66%) | — | survol du bouton primaire | — |
| `--color-focus` | = `--color-accent` | #f9a424 | anneau de focus | 9,36:1 |
| `--color-info` / `--color-info-bg` | hsl(215 85% 66%) / hsl(217 50% 17%) | #5f9cf2 / — | bandeau d'information (`.banner`) | 6,80:1 |
| `--color-warning` / `--color-warning-bg` | `yellow-300` hsl(52 95% 76%) / hsl(50 45% 13%) | #fcec88 / #302b12 | bandeau d'avertissement (`.banner.warn`) : jaune citron pâle | 15,80:1 |
| `--color-error` / `--color-error-bg` | hsl(355 85% 70%) / hsl(355 40% 16%) | #f4717c / — | bandeau d'erreur (`.banner.error`) | 6,78:1 |
| `--color-header-text` / `-text-muted` | = `slate-50` / `slate-200` | | en-tête : marque, page active, bouton de thème / liens de navigation | 13,42:1 / 7,74:1 sur l'en-tête |
| `--color-header-accent` / `--color-header-focus` | = `amber-400` | | en-tête : pastille de marque, soulignement de page active / anneau de focus | 7,50:1 sur l'en-tête |
| `--color-header-border` | = `slate-400` | | contour du bouton de thème, survol de navigation | ≥ 3:1 sur l'en-tête |
| `--color-header-hover` | = `royal-700` | | fond du bouton de thème survolé | — |

L'avertissement (jaune citron pâle, teinte 52) est **nettement distinct** de l'accent (orangé, teinte 36) : 16° de teinte et **1,69:1** entre eux (contre 1,27:1 en v1.1, R4 du QA, D81). `check-contrast.mjs` exige au moins 1,5:1 entre `--color-warning` et `--color-accent`, `--color-focus`, `--color-accent-fill`. L'avertissement n'apparaît que sur des bandeaux dont le texte dit ce qu'il signale.

### 2.1 bis Couleurs sémantiques — thème clair
Papier bleuté, encre bleu nuit, en-tête bleu roi soutenu sous texte clair. L'accent garde sa teinte : **ambre vif** (`amber-400`, celui du sombre) en fond sous texte bleu nuit, **ambre foncé** (`amber-700`) pour les traits et le focus sur fond clair, l'ambre vif sur blanc ne tenant que 2,0:1.

| Token | Valeur | Hex (minifié) | Usage | Contraste sur `--color-bg` |
|---|---|---|---|---|
| `--color-bg` | `paper-50` hsl(216 38% 97%) | #f4f7fa | fond de page | — |
| `--color-surface-1` | `paper-0` hsl(0 0% 100%) | #ffffff | panneaux, tableaux, courbes, pied de page | — |
| `--color-surface-2` | `paper-150` hsl(216 38% 93%) | #e6ecf4 | en-têtes de tableau, champs | — |
| `--color-surface-3` | `paper-250` hsl(216 34% 88%) | #d6deeb | survols, badge | — |
| `--color-row-alt` / `--color-row-hover` | `paper-100` / `paper-200` | #edf1f7 / #dae3f1 | rangée zébrée / survolée | — |
| `--color-surface-brand` | `royal-600` hsl(226 70% 34%) | #1a3693 | bandeau d'en-tête (bleu roi) | — |
| `--color-surface-brand-strong` / `--color-header-hover` | `royal-650` hsl(226 72% 26%) | #132972 | filet sous l'en-tête ; bouton de thème survolé ou appuyé | — |
| `--color-border-subtle` | `paper-300` hsl(216 26% 82%) | #c5cfdd | séparateurs (décoratif) | — |
| `--color-border-strong` | `ink-500` hsl(218 18% 45%) | #5e6d87 | contour des contrôles | 4,87:1 |
| `--color-text` | `ink-900` hsl(222 47% 11%) | #0f1729 | texte principal | 16,62:1 |
| `--color-text-muted` | `ink-600` hsl(219 22% 33%) | #424f67 | texte secondaire, winrate brut, en-têtes de tableau | 7,67:1 |
| `--color-text-on-accent` | `night-950` | #0a101f | texte sur l'accent | 9,36:1 sur l'accent vif |
| `--color-link` / `-hover` | `royal-550` hsl(226 74% 40%) / `royal-650` | #1b3eb1 / #132972 | liens, `summary` (bleu roi) | 8,24:1 / 12,30:1 |
| `--color-accent` | `amber-700` hsl(30 100% 32%) | #a35200 | trait accent sur la page (saison active) | 5,19:1 |
| `--color-accent-fill` / `-hover` | `amber-400` / `amber-300` | #f9a424 / #fcbe55 | fond du bouton primaire et du lien d'évitement | — |
| `--color-focus` | `amber-700` | #a35200 | anneau de focus sur la page | 5,19:1 (≥ 4,12:1 sur toutes les surfaces) |
| `--color-header-text` / `-text-muted` | `slate-50` / `royal-100` hsl(220 85% 90%) | #edf1f8 / #d0defb | en-tête : marque, page active, bouton / navigation | 9,30:1 / 7,79:1 sur l'en-tête |
| `--color-header-accent` / `--color-header-focus` | `amber-400` | #f9a424 | en-tête : pastille, page active / focus (ambre vif, sur bleu roi) | 5,20:1 sur l'en-tête |
| `--color-header-border` | `royal-100` | #d0defb | contour du bouton de thème | 7,79:1 sur l'en-tête |
| `--color-info` / `-bg` | `info-700` hsl(214 78% 40%) / `info-50` | #165bb6 / #e7f1fd | bandeau d'information | 6,09:1 |
| `--color-warning` / `-bg` | `warn-800` hsl(50 100% 17%) / `warn-50` | #574800 / #fdf3d3 | bandeau d'avertissement (olive foncé, teinte 50 ; 1,61:1 avec l'ambre foncé de l'accent, teinte 30 ; 4,44:1 avec l'ambre vif) | 8,37:1 |
| `--color-error` / `-bg` | `error-700` hsl(355 70% 44%) / `error-50` | #bf222f / #fdedee | bandeau d'erreur | 5,60:1 |
| `--shadow-1` / `--shadow-2` | ombres bleu nuit 12 % / 20 % | | élévation | — |

### 2.2 Couleurs de signaux et de données (thème sombre, puis clair)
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

**Thème clair** (contraste sur `--color-surface-1` ; minimum sur toutes les surfaces de signal entre parenthèses) :

| Token | Valeur | Hex | Contraste |
|---|---|---|---|
| `--signal-rising` | `teal-700` hsl(172 85% 24%) | #097163 | 5,91:1 (≥ 4,57:1) |
| `--signal-falling` | `rose-700` hsl(338 72% 41%) | #b41d54 | 6,47:1 (≥ 5,01:1) |
| `--signal-anomaly` | `violet-600` hsl(268 52% 47%) | #743ab6 | 6,95:1 (≥ 5,37:1) |
| `--chart-series-1` | `sky-700` hsl(210 80% 38%) | #1361ae | 6,27:1 ; sur la bande 4,94:1 |
| `--chart-band-opacity` | 0.16 | | étiquette d'axe sur la bande 6,50:1 |
| `--chart-series-2` | `mist-700` hsl(195 30% 34%) | #3d6471 | 6,44:1 (tirets) |
| `--chart-grid` | `paper-250` | #d6deeb | décoratif |
| `--chart-axis` / `--chart-marker` | `ink-600` | #424f67 | 8,25:1 |
| `--chart-zero` | `ink-900` | #0f1729 | 17,87:1 |

Teal / rose / violet plutôt que vert / rouge : les trois restent distinguables en deutéranopie et protanopie, et le symbole + le mot portent l'information de toute façon. Aucune couleur de données n'est l'accent ni une couleur de signal.

### 2.3 Typographie
Pile système `--font-sans` : `system-ui, -apple-system, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif` ; `--font-mono` pour `<code>`. `--font-numeric: tabular-nums` sur tableaux, KPI, signaux, bloc de fraîcheur, courbes.

| Token | Taille | Usage |
|---|---|---|
| `--font-size-xs` | 0.8125rem (13 px) | notes, intervalles, en-têtes de tableau, libellés KPI, badges |
| `--font-size-sm` | 0.875rem (14 px) | texte secondaire, tableaux à 360 px, valeur KPI **en mots** (statut de la fenêtre) |
| `--font-size-md` | 0.9375rem (15 px) | tableaux au bureau (≥ 48rem) |
| `--font-size-base` | 1rem (16 px) | texte courant, champs |
| `--font-size-lg` | 1.125rem (18 px) | marque, h3 |
| `--font-size-xl` | 1.25rem (20 px) | h2 |
| `--font-size-2xl` | 1.5rem (24 px) | h1 à 360 px, toute valeur KPI **qui est un nombre** (`dd.kpi-num` : decks, winrate moyen, adversaires hors segment) |
| `--font-size-3xl` | 1.875rem (30 px) | h1 au bureau |
| `--chart-font-size` / `-sm` | 12 / 11 unités SVG ; 8 / 7,25 dès 36rem ; 6,5 / 6 dès 48rem ; 9 / 8,25 dès 60rem (deux courbes par ligne) | étiquettes d'axes / « reset ». viewBox 300 de large (D78) : rendu mesuré des axes 12,4 px à 360 px (reset 11,4), 17,2 à 480, 14,7 à 600, 19,1 à 767, 16,3 à 800, 19,7 à 959, 13,2 à 960, 17,0 px à 1280 et au-delà (reset 15,6). Mêmes valeurs dans les deux thèmes ; remesuré en v1.2 (Playwright, `/cartes/26000007`) : 12,4 / 11,4 px à 360 px, 17,0 / 15,6 px à 1280 px. Les valeurs 9,3 et 17 px de la v1.0 et 22,7 px (avant L63) sont périmées (U5) |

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
| `--icon-card-w/h`, `-lg`, `-sm` | 36×43 px ; 48×58 px au bureau ; 28×34 px (icône réduite, au-dessus du nom, 1re colonne des tableaux de cartes < 48rem) |
| `--icon-fallback-stroke` | 2px (trait de la silhouette du repli d'icône) |
| `--icon-fallback-inset` / `-lg` / `-sm` | 6px / 8px / 5px : retrait de la silhouette par rapport au bord du repli, selon la taille de l'icône (36×43, 48×58, 28×34) |
| `--color-icon-fallback-bg` / `-border` / `-mark` | alias résolus dans le thème actif : `--color-surface-2` / `--color-border-subtle` / `--color-border-strong` (fond, bordure, silhouette du repli d'icône) |
| `--table-max-h` | 75vh (hauteur du tableau S2 au bureau, pour l'en-tête collant) |
| `--table-first-card` | largeur **fixe** de la 1re colonne collante des tableaux de cartes (`.table-cards`, S1 et S2) : 6.25rem (100 px) < 48rem, 11rem au bureau |
| `--table-first-min` / `-max` | bornes de la 1re colonne des autres tableaux : 8.5 / 11rem, 11 / 14rem au bureau |
| `--table-first-dates-min` / `-max` | 1re colonne courte des tableaux de S3 (`.table-dates`) : 4.5 / 7rem, 7 / 10rem au bureau |
| `--chart-halo-width` | 3px, 2px dès 36rem (halo de fond sous le texte des courbes, en unités SVG) |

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
| Focus | `:focus-visible`, `:where(a, summary, th button):focus-visible` | anneau accent 3 px décalé de 2 px ; anneau couleur texte sur fond accent. L'anneau suit le rayon propre de l'élément : le focus ne change plus la forme d'un contrôle (B12) ; seuls liens, `summary` et boutons de tri (sans rayon) prennent `--radius-sm` au focus. La page garde `scroll-padding-block: --space-2` pour que l'anneau ne soit pas coupé au bord de l'écran | focus clavier |
| Bouton — **non utilisé (réservé)** | `.btn`, `.btn-primary` | secondaire (surface 2, contour fort), primaire (accent, texte bleu nuit). Aucune page ne les emploie en v1.2 (le lien d'évitement reprend le style du primaire dans sa propre règle) ; gardés au catalogue pour un futur bouton (U4) | normal, survol, focus, appuyé, désactivé (`:disabled`, `aria-disabled`) — non vérifiables en rendu tant que non utilisés |
| Lien d'évitement | `.skip` | bouton primaire (`--color-accent-fill`), visible au focus ; anneau `--color-header-text` (il est posé sur l'en-tête) | caché, focus |
| En-tête / navigation | `header.site`, `.brand`, `nav a`, `nav a[aria-current='page']` ; tokens `--color-header-*` | marque avec pastille accent (pseudo-élément décoratif, original) | normal (texte secondaire de l'en-tête), survol (soulignement `--color-header-border`), focus (`--color-header-focus`), actif = page courante (texte, gras, soulignement accent 3 px) |
| Bouton de thème (M45) | `button#theme-toggle.theme-toggle` (`type="button"`, `hidden` dans le HTML), `.theme-to-light`, `.theme-to-dark` | pastille de 44 px, contour clair, pictogramme demi-disque décoratif (`::before`, sans texte) ; libellé = action : « Thème clair » en sombre, « Thème sombre » en clair (le libellé inactif est en `display: none`, hors du nom accessible) ; pas d'`aria-pressed` (D79) | caché sans JavaScript (`hidden`, ni affiché ni atteignable), normal, survol (fond bleu roi foncé, contour texte), focus (anneau ambre vif), appuyé (fond bleu roi foncé) ; pas d'état désactivé ni d'erreur |
| Panneau — **classe non utilisée (réservée)** | `.panel` ; son style (surface 1, bordure subtile, rayon `md`, ombre 1) est repris par `.table-scroll`, `figure.chart`, `.signals li`, tuiles KPI | — | — |
| Bandeau | `.banner`, `.banner.warn`, `.banner.error`, `[hidden]` | info (bordure bleue), avertissement (jaune), erreur (rouge) ; liseré gauche 6 px | affiché, masqué |
| Badge | `.badge` | neutre (pastille, contour fort) : « Top 100 d'abord » | — |
| Signal | `.signal-rising`, `.signal-falling`, `.signal-anomaly` (posent `--signal-color`), `.signal-symbol`, `.signal-title`, `.signal-group`, `.signals li` | titre de liste avec symbole encadré (S1), carte de signal à liseré coloré (S1), symbole coloré dans l'historique (S3) | — (non interactif) |
| Icône du site | `site/public/favicon.svg` (+ `favicon.ico`) | carré bleu roi `#132253` à coins arrondis, anneau et carré ambre `#f9a424` : la pastille de marque `.brand::before` agrandie (original) ; couleurs choisies hors motif de tag (`check:dist`) | — |
| Rangée de liens | `.link-row` (sur le `<p>`) | liens hors phrase en `inline-flex` de 44 px de haut : « Liste complète : Top S (n) · … », « Toutes les cartes du Top S » (B13) | comme Lien |
| Carte (icône + nom) | `.card`, `.card img`, `.card a` | lien ou texte ; dans la 1re colonne d'un tableau de cartes < 48rem : icône 28×34 au-dessus du nom | lien : comme Lien |
| Icône de carte et repli (v1.3, D86 (2)) | `.card::before` (repli), `.card img`, `.card img.is-broken` ; script de `site/src/components/CardName.astro` | `.card` est une grille : l'icône et le repli occupent la **même case** (36×43, 48×58 ≥ 48rem, 28×34 dans la 1re colonne des tableaux de cartes < 48rem), le nom la case voisine (ou la rangée du dessous quand l'icône est empilée). **Repli** : pseudo-élément sans texte (donc absent de l'arbre d'accessibilité, équivalent d'un `aria-hidden="true"` ; le nom reste le seul texte lu), fond `--color-icon-fallback-bg` (surface 2), bordure 1 px `--color-icon-fallback-border`, rayon `sm`, silhouette de carte intérieure (contour 2 px `--color-icon-fallback-mark`, retrait 5 à 8 px) : forme neutre et originale, aucune couleur de tendance ni reprise de la charte du jeu. Pas d'initiale : les lignes recréées par l'îlot de S2 (`scripts/card-table.ts`) n'ont pas de nom exploitable par CSS, et le repli doit être identique partout. **Image** : posée par-dessus, fond opaque (surface 2), `alt=""`, `referrerpolicy="no-referrer"`, chargée depuis `api-assets.clashroyale.com` seulement | **chargée** : l'image couvre le repli (rendu identique à la v1.2) ; **absente** (`icon = null`, pas de `<img>`) : le repli seul, nom aligné comme les autres ; **en échec** (serveur lent, bloqueur, hors ligne) : un écouteur `error` en capture sur `document` (couvre aussi les images créées par l'îlot) et un rattrapage des images déjà en échec ajoutent `is-broken` → `visibility: hidden`, le repli apparaît ; **sans JavaScript** : même boîte, Chromium dessine son pictogramme d'image cassée par-dessus le repli (Firefox n'en dessine pas pour `alt=""`) — mise en page inchangée, accepté. Aucun saut de mise en page dans les trois cas (positions mesurées identiques) |
| Sélecteur | `select`, `.controls`, `.controls label` | — | normal, survol, focus, désactivé |
| Tuile KPI | `dl.kpis` (paires `dt`/`dd`), `dd.kpi-num` | **Règle (U2)** : une valeur qui **est un nombre** — même suivie d'un intervalle, d'un effectif ou d'une phrase (« 60,0 % des decks… ») — prend `dd.kpi-num` (`--font-size-2xl`) ; seule une valeur **en mots** (statut de la fenêtre, « complète (7 jours) ») reste en `--font-size-sm`. La classe est posée dans la page, le texte n'est pas lu. Disposition par requête de conteneur `page` (largeur de `main` en `em`, donc texte agrandi compris) : < 20em une tuile par ligne ; 20–44em decks \| fenêtre puis winrate et adversaires en pleine largeur ; ≥ 44em 4 tuiles. Ordre visuel = ordre du DOM | — |
| Liste de faits | `dl.facts` | 1 colonne à 360 px, 2 colonnes au bureau | — |
| Tableau de données | `.table-scroll` (cadre défilant, région focusable), `.table-tall` (hauteur max, en-tête collant au bureau), `.table-cards` (1re colonne de carte, largeur fixe), `.table-dates` (1re colonne courte, S3), `.table-signal-last` (dernière colonne en texte), `table`, `caption`, `thead th` (collant, libellés sur deux lignes au besoin), `tbody th`, `td.muted`, `th.cell-text` / `td.cell-text` | rangées zébrées, 1re colonne collante ; **nombres à droite et tabulaires, colonnes de texte à gauche** (U3 : « Signal », « Segment », « Fenêtre » de l'historique de S3 ; « Signal du jour » de S2) ; < 48rem : cadre en pleine largeur d'écran (sans rayon ni bordure latérale, anneau du cadre à l'intérieur), cellules serrées (4 / 8 px). **Focus jamais masqué (B10)** : `scroll-padding` du cadre réduit la zone utile à une bande de 2 px au milieu de la partie non collante (horizontalement, et verticalement pour `.table-tall`) ; les navigateurs ne font défiler vers un élément focalisé que s'il est entièrement hors de cette zone, et le recentrent alors ; un élément qui la touche est déjà entier à l'écran | normal, survol de rangée, focus du cadre, focus d'un bouton ou d'un lien (toujours entier, anneau compris) |
| En-tête triable (S2) | `th[aria-sort] button` | ↕ ↑ ↓ en `::after` (élément flexible à part, collé au libellé), **couleur héritée de l'en-tête** (M38) ; colonne triée en couleur texte ; libellé sur deux lignes au besoin | normal (souligné pointillé), survol (souligné plein), focus, actif, désactivé (pendant le chargement) |
| Divulgation | `summary` | — | normal, survol, focus |
| Sélecteur de saison (S3) | `.seasons a`, `[aria-current='page']` | pastilles de 44 px | normal, survol, focus, actif (bordure accent 3 px, gras) |
| Graphique SVG | `figure.chart`, `.charts`, `.chart .grid`, `.axis-label`, `.marker`, `.zero`, `.band`, `.line`, `.line.dashed`, `circle`, `.legend`, `.swatch`, `.sw-*` | série 1 pleine + points + bande ; série 2 en tirets ; ligne 0 ; repère « reset » ; halo de fond sous tout texte | — |
| Code | `code` | — | — |
| Utilitaires (global.css) | `.muted`, `.small`, `.note`, `.detail`, `.freshness`, `h1 .subtitle` | — | — |

**Règles d'usage.**
- Un écart (`wr_rel`), un delta d'usage ou d'écart, un winrate : texte normal (`--color-text`) ou secondaire (`--color-text-muted` pour le winrate brut). Jamais de couleur de signal, jamais l'accent.
- La colonne « Signal du jour » de S2 est du texte (« ▲ RISING »…) produit par `lib/table.ts` : elle reste sans couleur (le symbole et le mot suffisent ; la coloriser demanderait de toucher la logique TypeScript). Elle est alignée à gauche (`.table-signal-last`, dernière colonne, car l'îlot de S2 recrée les cellules sans classe).
- Alignement : nombre (y compris « 10,8 % → 6,9 % », « 90 / 1 305 », intervalles) à droite ; mot ou libellé (type de signal, segment, fenêtre, nom de carte) à gauche.
- L'accent ne remplit jamais une grande surface hors bouton primaire et lien d'évitement.

## 4. Pages

Toutes les pages : en-tête (marque + navigation), puis `main.wrap` (largeur max 76rem, marges 1rem), bloc de fraîcheur (bandeaux éventuels + `.freshness`), contenu, pied de page (mention Supercell, mention fan, lien Mentions).

### En-tête commun
- **Composants :** `header.site`, `.brand`, `nav`, `.theme-toggle`, `.skip`.
- **Disposition (≥ 48rem) :** bandeau bleu roi (profond en sombre, soutenu en clair) ; une ligne : marque, navigation, bouton de thème calé à droite.
- **360 px (< 48rem) :** grille `brand toggle / nav nav` : marque à gauche et bouton de thème à droite sur la 1re ligne, les quatre liens sur la 2e ; tout fait 44 px de haut. Ordre du DOM et du clavier : évitement, marque, navigation, bouton de thème (le bouton, réglage de page, vient après la navigation ; sur mobile il est visuellement à droite de la marque).
- **Sans JavaScript :** pas de bouton (attribut `hidden`), la 1re ligne ne porte que la marque ; thème du système.

### S1 — Accueil, méta du jour (`/`)
- **Composants :** bandeaux, `.freshness`, `h1 .subtitle`, trois `.signal-group` (`.signal-title` avec symbole encadré, `.signals` de cartes de signal à liseré coloré, `.badge` « Top 100 d'abord », `.link-row` « Liste complète : Top S (n) »), `.controls` + `select`, `.table-scroll.table-cards` (top cartes : `.card`, nombres à droite, winrate brut en `td.muted`), `.link-row` « Toutes les cartes du Top S ».
- **Disposition (bureau) :** titre ; « Signaux du jour » : chaque liste en grille de cartes (colonnes de 22rem min.) ; « Les 10 cartes les plus jouées » : sélecteur puis tableau dans un panneau.
- **360 px :** cartes de signal en une colonne, lignes de chiffres qui reviennent à la ligne (la note « faible confiance » reste dans la ligne de l'écart) ; tableau en pleine largeur, 1re colonne de 100 px (icône réduite au-dessus du nom) : carte, usage et écart visibles sans défilement (écart 193–283 px). Liens hors phrase de 44 px. Aucun défilement horizontal de page.

### S2 — Tableau des cartes (`/cartes`)
- **Composants :** `.banner.error` (erreur de chargement), `.controls` (deux `select`), `dl.kpis` (4 tuiles : decks, fenêtre, winrate moyen d'un deck, adversaires hors segment ; `dd.kpi-num` sur les trois valeurs chiffrées), note `.small.muted`, `.table-scroll.table-tall.table-cards.table-signal-last` avec `th[aria-sort] button`.
- **Disposition (bureau) :** sélecteurs côte à côte ; 4 tuiles KPI sur une ligne ; tableau limité à 75vh, en-tête collant en haut du cadre et 1re colonne collante (11rem) à gauche, rangées zébrées, survol de rangée ; libellés d'en-tête sur deux lignes : les 11 colonnes tiennent dans le cadre à 1280 px (1 182 px dans 1 182, R2), sans défilement horizontal.
- **360 px :** sélecteurs côte à côte (9rem min.) ; tuiles decks \| fenêtre puis winrate et adversaires en pleine largeur (une tuile par ligne dès 130 % de texte) ; tableau en pleine largeur d'écran, sans hauteur maximale (pas de double défilement vertical), 1re colonne collante de 100 px : **carte (0–100), usage (100–193), delta (193–253), écart (253–343 à 351 px) visibles sans défilement** dans les 15 vues segment × fenêtre (D59 (4), E10). Le reste défile dans le cadre.

### S3 — Page d'une carte (`/cartes/{id}`, `/cartes/{id}/saison/{s}`)
- **Composants :** `h1` avec `.card` (icône + nom), `h2` de section, tableaux segment × fenêtre (`.table-scroll.table-dates`), `.seasons` (pastilles), `.charts` de `figure.chart` (légende `.legend`), `details/summary` + tableau équivalent (`.table-dates`), historique des signaux (`.table-dates` ; `.signal-symbol` coloré + type écrit ; colonnes Signal, Segment, Fenêtre en `.cell-text`, à gauche).
- **Disposition (bureau) :** deux courbes côte à côte par segment (≥ 60rem) ; tableaux pleine largeur.
- **360 px :** courbes empilées, pleine largeur (étiquettes d'axes 12,4 px, « reset » 11,4 px, halo de fond) ; tableaux défilants dans leur cadre. Au bureau (≥ 60rem), deux courbes par ligne, étiquettes 17 / 15,6 px à 1280 px, sans chevauchement (mesuré à 360, 480, 600, 767, 800, 959, 960, 1100, 1280 et 1440 px sur six cartes).

### S4 — Méthode (`/methode`)
- **Composants :** titres, listes, `code`, `dl.facts`, tableau des seuils (`.table-scroll`).
- **360 px :** `dl.facts` en une colonne ; `code` peut se couper (`overflow-wrap: anywhere`), les autres mots longs aussi (`overflow-wrap: break-word` sur la page) : plus de débordement à 200 % ; tableau des seuils en pleine largeur.

### S5 — Mentions (`/mentions`) et pied de page
- **Composants :** titres, paragraphes, liens ; `footer.site` sur surface 1, texte secondaire, mots forts en couleur texte ; lien « Mentions » de 44 px.
- **360 px :** texte en une colonne ; l'adresse de la Fan Content Policy se coupe à 200 % au lieu d'élargir la page.

## 5. Accessibilité

Tout vaut **dans les deux thèmes**.
- [x] Contraste du texte ≥ 4,5:1, gros texte et éléments graphiques ≥ 3:1 : **calculé** par `site/src/ui/check-contrast.mjs` (formule WCAG 2.x, résolution des `var()` de `tokens.css`, thème par thème) ; 86 paires par thème, 172 au total, toutes conformes (tableaux ci-dessous), dont 3 paires de **distinction** accent / avertissement (≥ 1,5:1). axe-core 4.14.1 (WCAG 2.0/2.1/2.2 A et AA + bonnes pratiques) à 360 et 1280 px sur S1, S2, S2 trié, S3, S3 saison (tableaux équivalents ouverts), S4, S5, en sombre et en clair : aucune violation (28 analyses, v1.2). v1.3 : S1, S2, S3 (carte avec icône, carte à `icon = null`) icônes bloquées, 360 et 1280 px, deux thèmes : aucune violation (16 analyses).
- [x] Information jamais portée par la couleur seule : signaux = symbole (▲ ▼ ◆) + type écrit + texte ; page active = gras + soulignement ; tri = flèche ; bandeaux = texte explicite ; courbes = plein / tirets / points + légende + tableau équivalent ; thème = libellé écrit du bouton.
- [x] M38 dans les deux thèmes : aucun écart, delta ni winrate coloré ; l'accent n'est jamais une tendance ; ↕ ↑ ↓ héritent de la couleur de l'en-tête ; seules les classes `.signal-*` portent une couleur de signal.
- [x] Cibles ≥ 44 px : liens de navigation, bouton de thème (128 × 44 px), liens de carte, sélecteurs, boutons de tri, `summary`, pastilles de saison, lien « Mentions », lien d'évitement, liens « Liste complète : Top S (n) » et « Toutes les cartes du Top S » de S1 (`.link-row`, 44 px mesurés à 360 et 1280 px, B13). Exceptions admises par WCAG 2.5.8 : liens dans une phrase (« Méthode », « pourquoi une référence »).
- [x] Focus visible : sur la page, anneau accent 3 px (ambre vif en sombre, ≥ 6,6:1 ; ambre foncé en clair, ≥ 4,1:1) ; dans l'en-tête, anneau ambre vif (≥ 5,2:1 sur le bleu roi dans les deux thèmes) ; anneau couleur texte de l'en-tête sur le lien d'évitement. Ordre clavier : évitement, marque, navigation, bouton de thème, contenu. **Focus jamais masqué (WCAG 2.4.11, B10)** : sur S2, en Tab puis Maj+Tab à travers le cadre, les 11 boutons de tri et 60 liens de carte, aucun élément ni anneau n'est masqué par la colonne ou l'en-tête collants, ni coupé par le cadre ou l'écran (Playwright, 144 focus par vue, sombre et clair, 360 et 1280 px). Aucune déformation au focus (`select` : 8 px de rayon avant et pendant le focus, B12).
- [x] Bouton de thème : `<button type="button">`, activable à la souris, à `Entrée` et à `Espace` ; nom accessible = libellé visible ; sans JavaScript, attribut `hidden` (ni affiché ni atteignable) et « Aller au contenu » reste le 1er élément atteignable ; `color-scheme` suit le thème (contrôles natifs, barres de défilement).
- [x] Pas de flash : `data-theme` posé par le script du `<head>` avant l'insertion de `<body>` (vérifié par Playwright : valeur relevée à l'insertion de `<body>` et à la 1re image = valeur finale, dans les cas préférence claire, sombre, choix mémorisé).
- [x] `prefers-reduced-motion` : durées à 0 ms (aucune transition de thème animée).
- [x] Pas de défilement horizontal de page à 360 et 1280 px (S1–S5, deux thèmes), **y compris avec le texte à 150 % et 200 %** (B14 ; S4 et S5 aussi) ; S2 et S1 à 360 px : colonnes carte, usage et écart visibles sans défilement dans les deux thèmes (E10).
- [x] Repli d'icône de carte (v1.3) : icônes bloquées (`page.route` → `abort`), aucune image cassée visible sur S1, S2, S3 (deux thèmes, 360 et 1280 px) ; positions de chaque `.card` et de ses enfants, et hauteur de page, identiques à celles obtenues avec une image locale servie à la place ; aucun hôte externe autre que `api-assets.clashroyale.com`. Captures `docs/design/screens/icone_repli_{sombre,clair}_1280.png` (une icône sur trois en échec).
- [x] Icône du site : `/favicon.svg` et `/favicon.ico` servis (200), plus d'erreur 404 dans la console (B15).

### Contrastes calculés (sortie de `node src/ui/check-contrast.mjs`, v1.3)

#### Thème sombre
| Avant-plan | Fond | Contraste | Minimum | Conforme | Usage |
|---|---|---|---|---|---|
| `--color-text` | `--color-bg` | 16.75:1 | 4.5:1 | oui | texte principal |
| `--color-text` | `--color-surface-1` | 15.46:1 | 4.5:1 | oui | texte principal |
| `--color-text` | `--color-surface-2` | 13.85:1 | 4.5:1 | oui | texte principal |
| `--color-text` | `--color-surface-3` | 11.81:1 | 4.5:1 | oui | texte principal |
| `--color-text` | `--color-row-alt` | 14.65:1 | 4.5:1 | oui | texte principal |
| `--color-text` | `--color-row-hover` | 12.64:1 | 4.5:1 | oui | texte principal |
| `--color-text` | `--color-info-bg` | 13.36:1 | 4.5:1 | oui | texte principal |
| `--color-text` | `--color-warning-bg` | 12.53:1 | 4.5:1 | oui | texte principal |
| `--color-text` | `--color-error-bg` | 14.04:1 | 4.5:1 | oui | texte principal |
| `--color-text-muted` | `--color-bg` | 9.65:1 | 4.5:1 | oui | texte secondaire, en-têtes de tableau, notes |
| `--color-text-muted` | `--color-surface-1` | 8.91:1 | 4.5:1 | oui | texte secondaire, en-têtes de tableau, notes |
| `--color-text-muted` | `--color-surface-2` | 7.98:1 | 4.5:1 | oui | texte secondaire, en-têtes de tableau, notes |
| `--color-text-muted` | `--color-surface-3` | 6.81:1 | 4.5:1 | oui | texte secondaire, en-têtes de tableau, notes |
| `--color-text-muted` | `--color-row-alt` | 8.44:1 | 4.5:1 | oui | texte secondaire, en-têtes de tableau, notes |
| `--color-text-muted` | `--color-row-hover` | 7.28:1 | 4.5:1 | oui | texte secondaire, en-têtes de tableau, notes |
| `--color-link` | `--color-bg` | 8.87:1 | 4.5:1 | oui | lien, summary |
| `--color-link` | `--color-surface-1` | 8.19:1 | 4.5:1 | oui | lien, summary |
| `--color-link` | `--color-surface-2` | 7.34:1 | 4.5:1 | oui | lien, summary |
| `--color-link` | `--color-surface-3` | 6.25:1 | 4.5:1 | oui | lien, summary |
| `--color-link` | `--color-row-alt` | 7.76:1 | 4.5:1 | oui | lien, summary |
| `--color-link` | `--color-row-hover` | 6.69:1 | 4.5:1 | oui | lien, summary |
| `--color-link-hover` | `--color-bg` | 11.64:1 | 4.5:1 | oui | lien survolé |
| `--color-link-hover` | `--color-surface-1` | 10.74:1 | 4.5:1 | oui | lien survolé |
| `--color-link-hover` | `--color-row-hover` | 8.78:1 | 4.5:1 | oui | lien survolé |
| `--color-text-on-accent` | `--color-accent-fill` | 9.36:1 | 4.5:1 | oui | texte sur accent (lien d’évitement, bouton primaire) |
| `--color-text-on-accent` | `--color-accent-hover` | 11.42:1 | 4.5:1 | oui | texte sur accent (lien d’évitement, bouton primaire) |
| `--color-accent` | `--color-bg` | 9.36:1 | 3:1 | oui | accent graphique : saison active |
| `--color-accent` | `--color-surface-1` | 8.64:1 | 3:1 | oui | accent graphique : saison active |
| `--color-accent` | `--color-surface-2` | 7.74:1 | 3:1 | oui | accent graphique : saison active |
| `--color-accent` | `--color-bg` | 9.36:1 | 4.5:1 | oui | accent comme texte éventuel |
| `--color-accent` | `--color-surface-1` | 8.64:1 | 4.5:1 | oui | accent comme texte éventuel |
| `--color-focus` | `--color-bg` | 9.36:1 | 3:1 | oui | anneau de focus (page) |
| `--color-focus` | `--color-surface-1` | 8.64:1 | 3:1 | oui | anneau de focus (page) |
| `--color-focus` | `--color-surface-2` | 7.74:1 | 3:1 | oui | anneau de focus (page) |
| `--color-focus` | `--color-surface-3` | 6.60:1 | 3:1 | oui | anneau de focus (page) |
| `--color-focus` | `--color-row-alt` | 8.19:1 | 3:1 | oui | anneau de focus (page) |
| `--color-focus` | `--color-row-hover` | 7.06:1 | 3:1 | oui | anneau de focus (page) |
| `--color-accent-fill` | `--color-surface-brand` | 7.50:1 | 3:1 | oui | lien d’évitement posé sur l’en-tête |
| `--color-border-strong` | `--color-bg` | 4.62:1 | 3:1 | oui | contour des contrôles (select, saison, badge) |
| `--color-border-strong` | `--color-surface-1` | 4.26:1 | 3:1 | oui | contour des contrôles (select, saison, badge) |
| `--color-border-strong` | `--color-surface-2` | 3.82:1 | 3:1 | oui | contour des contrôles (select, saison, badge) |
| `--color-icon-fallback-mark` | `--color-icon-fallback-bg` | 3.82:1 | 3:1 | oui | repli d’icône : silhouette sur le fond du repli |
| `--color-header-text` | `--color-surface-brand` | 13.42:1 | 4.5:1 | oui | en-tête : marque, page active, bouton de thème (normal, survol, appuyé) |
| `--color-header-text` | `--color-header-hover` | 11.27:1 | 4.5:1 | oui | en-tête : marque, page active, bouton de thème (normal, survol, appuyé) |
| `--color-header-text` | `--color-surface-brand-strong` | 11.27:1 | 4.5:1 | oui | en-tête : marque, page active, bouton de thème (normal, survol, appuyé) |
| `--color-header-text-muted` | `--color-surface-brand` | 7.74:1 | 4.5:1 | oui | en-tête : liens de navigation |
| `--color-header-accent` | `--color-surface-brand` | 7.50:1 | 3:1 | oui | en-tête : pastille de marque, soulignement de la page active |
| `--color-header-focus` | `--color-surface-brand` | 7.50:1 | 3:1 | oui | en-tête : anneau de focus |
| `--color-header-focus` | `--color-header-hover` | 6.30:1 | 3:1 | oui | en-tête : anneau de focus |
| `--color-header-text` | `--color-surface-brand` | 13.42:1 | 3:1 | oui | anneau du lien d’évitement (sur l’en-tête) |
| `--color-header-border` | `--color-surface-brand` | 3.70:1 | 3:1 | oui | en-tête : contour du bouton de thème, survol de navigation |
| `--color-info` | `--color-info-bg` | 5.42:1 | 3:1 | oui | bordure bandeau info |
| `--color-info` | `--color-bg` | 6.80:1 | 3:1 | oui | bordure bandeau info |
| `--color-warning` | `--color-warning-bg` | 11.82:1 | 3:1 | oui | bordure bandeau avertissement |
| `--color-warning` | `--color-bg` | 15.80:1 | 3:1 | oui | bordure bandeau avertissement |
| `--color-error` | `--color-error-bg` | 5.68:1 | 3:1 | oui | bordure bandeau erreur |
| `--color-error` | `--color-bg` | 6.78:1 | 3:1 | oui | bordure bandeau erreur |
| `--color-text-muted` | `--color-info-bg` | 7.70:1 | 4.5:1 | oui | texte secondaire dans un bandeau |
| `--color-text-muted` | `--color-warning-bg` | 7.22:1 | 4.5:1 | oui | texte secondaire dans un bandeau |
| `--color-text-muted` | `--color-error-bg` | 8.09:1 | 4.5:1 | oui | texte secondaire dans un bandeau |
| `--color-warning` | `--color-accent` | 1.69:1 | 1.5:1 | oui | avertissement distinct de l’accent (bordure de bandeau / accent, focus, lien d’évitement) |
| `--color-warning` | `--color-focus` | 1.69:1 | 1.5:1 | oui | avertissement distinct de l’accent (bordure de bandeau / accent, focus, lien d’évitement) |
| `--color-warning` | `--color-accent-fill` | 1.69:1 | 1.5:1 | oui | avertissement distinct de l’accent (bordure de bandeau / accent, focus, lien d’évitement) |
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

#### Thème clair
| Avant-plan | Fond | Contraste | Minimum | Conforme | Usage |
|---|---|---|---|---|---|
| `--color-text` | `--color-bg` | 16.62:1 | 4.5:1 | oui | texte principal |
| `--color-text` | `--color-surface-1` | 17.87:1 | 4.5:1 | oui | texte principal |
| `--color-text` | `--color-surface-2` | 15.04:1 | 4.5:1 | oui | texte principal |
| `--color-text` | `--color-surface-3` | 13.20:1 | 4.5:1 | oui | texte principal |
| `--color-text` | `--color-row-alt` | 15.77:1 | 4.5:1 | oui | texte principal |
| `--color-text` | `--color-row-hover` | 13.82:1 | 4.5:1 | oui | texte principal |
| `--color-text` | `--color-info-bg` | 15.66:1 | 4.5:1 | oui | texte principal |
| `--color-text` | `--color-warning-bg` | 16.12:1 | 4.5:1 | oui | texte principal |
| `--color-text` | `--color-error-bg` | 15.77:1 | 4.5:1 | oui | texte principal |
| `--color-text-muted` | `--color-bg` | 7.67:1 | 4.5:1 | oui | texte secondaire, en-têtes de tableau, notes |
| `--color-text-muted` | `--color-surface-1` | 8.25:1 | 4.5:1 | oui | texte secondaire, en-têtes de tableau, notes |
| `--color-text-muted` | `--color-surface-2` | 6.94:1 | 4.5:1 | oui | texte secondaire, en-têtes de tableau, notes |
| `--color-text-muted` | `--color-surface-3` | 6.09:1 | 4.5:1 | oui | texte secondaire, en-têtes de tableau, notes |
| `--color-text-muted` | `--color-row-alt` | 7.28:1 | 4.5:1 | oui | texte secondaire, en-têtes de tableau, notes |
| `--color-text-muted` | `--color-row-hover` | 6.38:1 | 4.5:1 | oui | texte secondaire, en-têtes de tableau, notes |
| `--color-link` | `--color-bg` | 8.24:1 | 4.5:1 | oui | lien, summary |
| `--color-link` | `--color-surface-1` | 8.86:1 | 4.5:1 | oui | lien, summary |
| `--color-link` | `--color-surface-2` | 7.45:1 | 4.5:1 | oui | lien, summary |
| `--color-link` | `--color-surface-3` | 6.54:1 | 4.5:1 | oui | lien, summary |
| `--color-link` | `--color-row-alt` | 7.82:1 | 4.5:1 | oui | lien, summary |
| `--color-link` | `--color-row-hover` | 6.85:1 | 4.5:1 | oui | lien, summary |
| `--color-link-hover` | `--color-bg` | 12.30:1 | 4.5:1 | oui | lien survolé |
| `--color-link-hover` | `--color-surface-1` | 13.23:1 | 4.5:1 | oui | lien survolé |
| `--color-link-hover` | `--color-row-hover` | 10.23:1 | 4.5:1 | oui | lien survolé |
| `--color-text-on-accent` | `--color-accent-fill` | 9.36:1 | 4.5:1 | oui | texte sur accent (lien d’évitement, bouton primaire) |
| `--color-text-on-accent` | `--color-accent-hover` | 11.42:1 | 4.5:1 | oui | texte sur accent (lien d’évitement, bouton primaire) |
| `--color-accent` | `--color-bg` | 5.19:1 | 3:1 | oui | accent graphique : saison active |
| `--color-accent` | `--color-surface-1` | 5.58:1 | 3:1 | oui | accent graphique : saison active |
| `--color-accent` | `--color-surface-2` | 4.69:1 | 3:1 | oui | accent graphique : saison active |
| `--color-accent` | `--color-bg` | 5.19:1 | 4.5:1 | oui | accent comme texte éventuel |
| `--color-accent` | `--color-surface-1` | 5.58:1 | 4.5:1 | oui | accent comme texte éventuel |
| `--color-focus` | `--color-bg` | 5.19:1 | 3:1 | oui | anneau de focus (page) |
| `--color-focus` | `--color-surface-1` | 5.58:1 | 3:1 | oui | anneau de focus (page) |
| `--color-focus` | `--color-surface-2` | 4.69:1 | 3:1 | oui | anneau de focus (page) |
| `--color-focus` | `--color-surface-3` | 4.12:1 | 3:1 | oui | anneau de focus (page) |
| `--color-focus` | `--color-row-alt` | 4.92:1 | 3:1 | oui | anneau de focus (page) |
| `--color-focus` | `--color-row-hover` | 4.31:1 | 3:1 | oui | anneau de focus (page) |
| `--color-accent-fill` | `--color-surface-brand` | 5.20:1 | 3:1 | oui | lien d’évitement posé sur l’en-tête |
| `--color-border-strong` | `--color-bg` | 4.87:1 | 3:1 | oui | contour des contrôles (select, saison, badge) |
| `--color-border-strong` | `--color-surface-1` | 5.23:1 | 3:1 | oui | contour des contrôles (select, saison, badge) |
| `--color-border-strong` | `--color-surface-2` | 4.40:1 | 3:1 | oui | contour des contrôles (select, saison, badge) |
| `--color-icon-fallback-mark` | `--color-icon-fallback-bg` | 4.40:1 | 3:1 | oui | repli d’icône : silhouette sur le fond du repli |
| `--color-header-text` | `--color-surface-brand` | 9.30:1 | 4.5:1 | oui | en-tête : marque, page active, bouton de thème (normal, survol, appuyé) |
| `--color-header-text` | `--color-header-hover` | 11.68:1 | 4.5:1 | oui | en-tête : marque, page active, bouton de thème (normal, survol, appuyé) |
| `--color-header-text` | `--color-surface-brand-strong` | 11.68:1 | 4.5:1 | oui | en-tête : marque, page active, bouton de thème (normal, survol, appuyé) |
| `--color-header-text-muted` | `--color-surface-brand` | 7.79:1 | 4.5:1 | oui | en-tête : liens de navigation |
| `--color-header-accent` | `--color-surface-brand` | 5.20:1 | 3:1 | oui | en-tête : pastille de marque, soulignement de la page active |
| `--color-header-focus` | `--color-surface-brand` | 5.20:1 | 3:1 | oui | en-tête : anneau de focus |
| `--color-header-focus` | `--color-header-hover` | 6.53:1 | 3:1 | oui | en-tête : anneau de focus |
| `--color-header-text` | `--color-surface-brand` | 9.30:1 | 3:1 | oui | anneau du lien d’évitement (sur l’en-tête) |
| `--color-header-border` | `--color-surface-brand` | 7.79:1 | 3:1 | oui | en-tête : contour du bouton de thème, survol de navigation |
| `--color-info` | `--color-info-bg` | 5.74:1 | 3:1 | oui | bordure bandeau info |
| `--color-info` | `--color-bg` | 6.09:1 | 3:1 | oui | bordure bandeau info |
| `--color-warning` | `--color-warning-bg` | 8.12:1 | 3:1 | oui | bordure bandeau avertissement |
| `--color-warning` | `--color-bg` | 8.37:1 | 3:1 | oui | bordure bandeau avertissement |
| `--color-error` | `--color-error-bg` | 5.32:1 | 3:1 | oui | bordure bandeau erreur |
| `--color-error` | `--color-bg` | 5.60:1 | 3:1 | oui | bordure bandeau erreur |
| `--color-text-muted` | `--color-info-bg` | 7.23:1 | 4.5:1 | oui | texte secondaire dans un bandeau |
| `--color-text-muted` | `--color-warning-bg` | 7.44:1 | 4.5:1 | oui | texte secondaire dans un bandeau |
| `--color-text-muted` | `--color-error-bg` | 7.28:1 | 4.5:1 | oui | texte secondaire dans un bandeau |
| `--color-warning` | `--color-accent` | 1.61:1 | 1.5:1 | oui | avertissement distinct de l’accent (bordure de bandeau / accent, focus, lien d’évitement) |
| `--color-warning` | `--color-focus` | 1.61:1 | 1.5:1 | oui | avertissement distinct de l’accent (bordure de bandeau / accent, focus, lien d’évitement) |
| `--color-warning` | `--color-accent-fill` | 4.44:1 | 1.5:1 | oui | avertissement distinct de l’accent (bordure de bandeau / accent, focus, lien d’évitement) |
| `--signal-rising` | `--color-bg` | 5.50:1 | 4.5:1 | oui | symbole et bordure RISING |
| `--signal-rising` | `--color-surface-1` | 5.91:1 | 4.5:1 | oui | symbole et bordure RISING |
| `--signal-rising` | `--color-surface-2` | 4.97:1 | 4.5:1 | oui | symbole et bordure RISING |
| `--signal-rising` | `--color-row-alt` | 5.21:1 | 4.5:1 | oui | symbole et bordure RISING |
| `--signal-rising` | `--color-row-hover` | 4.57:1 | 4.5:1 | oui | symbole et bordure RISING |
| `--signal-falling` | `--color-bg` | 6.02:1 | 4.5:1 | oui | symbole et bordure FALLING |
| `--signal-falling` | `--color-surface-1` | 6.47:1 | 4.5:1 | oui | symbole et bordure FALLING |
| `--signal-falling` | `--color-surface-2` | 5.45:1 | 4.5:1 | oui | symbole et bordure FALLING |
| `--signal-falling` | `--color-row-alt` | 5.71:1 | 4.5:1 | oui | symbole et bordure FALLING |
| `--signal-falling` | `--color-row-hover` | 5.01:1 | 4.5:1 | oui | symbole et bordure FALLING |
| `--signal-anomaly` | `--color-bg` | 6.46:1 | 4.5:1 | oui | symbole et bordure ANOMALY |
| `--signal-anomaly` | `--color-surface-1` | 6.95:1 | 4.5:1 | oui | symbole et bordure ANOMALY |
| `--signal-anomaly` | `--color-surface-2` | 5.84:1 | 4.5:1 | oui | symbole et bordure ANOMALY |
| `--signal-anomaly` | `--color-row-alt` | 6.13:1 | 4.5:1 | oui | symbole et bordure ANOMALY |
| `--signal-anomaly` | `--color-row-hover` | 5.37:1 | 4.5:1 | oui | symbole et bordure ANOMALY |
| `--chart-series-1` | `--chart-bg` | 6.27:1 | 3:1 | oui | courbe principale, points |
| `--chart-series-2` | `--chart-bg` | 6.44:1 | 3:1 | oui | courbe 7 j (tirets) |
| `--chart-zero` | `--chart-bg` | 17.87:1 | 3:1 | oui | ligne 0 |
| `--chart-axis` | `--chart-bg` | 8.25:1 | 4.5:1 | oui | étiquettes d’axes |
| `--chart-marker` | `--chart-bg` | 8.25:1 | 4.5:1 | oui | repère et texte « reset » |
| (composée) | (composée) | 4.94:1 | 3:1 | oui | courbe principale sur la bande de Wilson |
| (composée) | (composée) | 5.08:1 | 3:1 | oui | courbe 7 j sur la bande de Wilson |
| (composée) | (composée) | 6.50:1 | 4.5:1 | oui | étiquette d’axe sur la bande (cas extrême) |

172 paires, 0 sous le seuil ; valeurs ressemblant à un tag : aucune ; bloc clair = copie `@media` : conforme

## 6. Valeurs restées en dur (dimensions de mise en page, pas des tokens de thème)
- Largeur min. des cartes de signal (22rem), largeur min. des sélecteurs (9rem), points de rupture (48rem, 60rem), taille de la pastille de marque (0.875rem) et du symbole de signal (1.75rem), échantillons de légende (1.25rem × 0.75rem), épaisseurs de trait SVG (1 à 2.25), tirets SVG (3 3, 6 3), décalage `-999px` du lien d'évitement, `0.9em` de `code`, décalages de soulignement (0.18em, 0.25em). Les largeurs de 1re colonne de tableau sont devenues des tokens (`--table-first-*`, §2.4).
- **Complément v1.2 (U1)**, valeurs de présentation qui ne sont ni des couleurs ni des tailles de police :
  - approche des lettres : `0.01em` (`.brand`), `-0.01em` (`h1`) ; `0` (`h1 .subtitle`) ;
  - interlignes en `rem` : `1.75rem` (`.skip`, pour 44 px de haut avec son espacement) et `1.5rem` (`.badge`) ;
  - pastille de marque : `box-shadow: inset 0 0 0 3px …, 0 0 0 2px …` (anneau intérieur et extérieur, mêmes proportions dans `favicon.svg`) ;
  - échantillons de légende : traits de `3px` (`.sw-usage`, `.sw-rel`), `2px` (`.sw-zero`), `border-top: 3px dashed` (`.sw-usage7`), pour reproduire l'épaisseur des courbes ;
  - `padding: 0 0.3em` de `code` ; `text-decoration-thickness: 1px` / `2px` (lien normal / survolé) ;
  - demi-disque du bouton de thème : `border: 2px`, `border-radius: 50%` ;
  - bande de `scroll-padding` du cadre de tableau : `50%` et `1px` (§3, B10), et `calc(50% - 1px)` en vertical pour `.table-tall` ;
  - seuils des requêtes de conteneur des tuiles KPI : `20em`, `44em` (en `em` à dessein : ils suivent la taille du texte) ; seuil `47.99rem` (complément de 48rem).
  - Devenus des tokens en v1.2 : l'ombre de la 1re colonne (`var(--border-width) 0 0`) et la marge de la saison active (`calc(var(--space-3) - var(--border-width-strong) + var(--border-width))`).
- Icône du site (`favicon.svg`) : couleurs écrites en hexadécimal dans le SVG (`#132253`, `#f9a424`, valeurs de `royal-800` et `amber-400`), car un fichier statique ne lit pas les tokens ; aucune ne ressemble à un tag.
- Géométrie des courbes dans `site/src/config.ts` (`CHART` : viewBox 300 × 180, marges {12, 20, 34, 68}, rayon des points, D78) : hors du périmètre du design system ; elle fixe la marge gauche qui limite la taille des étiquettes d'axes.
- Pictogramme du bouton de thème (0.875rem, ombre intérieure de 0.4375rem) ; aucun `transparent` dans un dégradé (le minifieur l'écrit `#0000`, motif de tag).

## 6 bis. Maquettes

Maquettes HTML autonomes (ouvertes sans serveur ni réseau, 360 à 1440 px), qui lient en relatif les **vrais** `site/src/ui/tokens.css`, `components.css` et `site/src/styles/global.css` ; les styles proposés (non encore dans `site/`) sont dans un bloc `<style>` commenté « Propositions L76 » en tête de chaque fichier, sur tokens existants uniquement. Captures par `node .claude/scripts/game-studio/capture-screens.mjs docs/design/screens docs/design/captures` (1280 × 800 « bureau », 390 × 844 « mobile », aucune alerte). Les PNG de `docs/design/screens/*.png` (L60–L73) restent les captures historiques du site.

| Écran | Maquette | Captures | Propositions (`PARCOURS.md` §5) | Statut |
|---|---|---|---|---|
| S1 Accueil, jour avec signaux | `docs/design/screens/l76-s1-accueil.html` | `docs/design/captures/l76-s1-accueil--bureau.png`, `--mobile.png` | R1, R3, R4, R5, R6, R9, R10 | proposé (R4, R6 à trancher) |
| S1 Accueil, jour d'ouverture | `docs/design/screens/l76-s1-ouverture.html` | `l76-s1-ouverture--bureau.png`, `--mobile.png` | R2 (Q32), R1, R3 | proposé |
| S2 Tableau des cartes, recherche active | `docs/design/screens/l76-s2-cartes.html` | `l76-s2-cartes--bureau.png`, `--mobile.png` | R6, R7 | proposé (R6 à trancher) |
| S3 Page d'une carte | `docs/design/screens/l76-s3-carte.html` | `l76-s3-carte--bureau.png`, `--mobile.png` | R8, R3, R9 | proposé |
| En-tête (B16) et symbole RISING | `docs/design/screens/l76-entete.html` (+ cadre `docs/design/screens/cadres/entete.html` chargé en `iframe` de 360 et 320 px) | `l76-entete--bureau.png`, `--mobile.png` | R10, R11 | proposé (mineur) |

**Refonte de S1, lot L77 (D95, `PARCOURS.md` v1.1, revue L77)** : trois variantes à trancher par l'humain, de la plus prudente à la plus épurée ; chaque maquette existe en thème sombre et en thème clair (`-clair`). Styles proposés dans un bloc `<style>` « Propositions L77 », sur tokens existants uniquement.

| Écran | Maquette | Captures (bureau 1280 × 800, mobile 390 × 844) | Statut |
|---|---|---|---|
| S1 variante A (prudente : une ligne par signal) | `docs/design/screens/l77-s1-a.html`, `l77-s1-a-clair.html` | `docs/design/captures/l77-s1-a--bureau.png`, `--mobile.png` ; `l77-s1-a-clair--bureau.png`, `--mobile.png` | proposé |
| S1 variante B (résumé du jour, trois blocs) | `docs/design/screens/l77-s1-b.html`, `l77-s1-b-clair.html` | `l77-s1-b--bureau.png`, `--mobile.png` ; `l77-s1-b-clair--…` | proposé (repli recommandé) |
| S1 variante B, jour d'ouverture (R2) | `docs/design/screens/l77-s1-b-ouverture.html`, `-clair` | `l77-s1-b-ouverture--bureau.png`, `--mobile.png` ; `-clair--…` | proposé |
| S1 variante C (épurée : phrase-titre + lignes dépliables) | `docs/design/screens/l77-s1-c.html`, `l77-s1-c-clair.html` | `l77-s1-c--bureau.png`, `--mobile.png` ; `l77-s1-c-clair--…` | proposé (**recommandé**) |
| S1 variante C, jour d'ouverture (R2) | `docs/design/screens/l77-s1-c-ouverture.html`, `-clair` | `l77-s1-c-ouverture--bureau.png`, `--mobile.png` ; `-clair--…` | proposé |

**Composants proposés L77 (non appliqués ; v1.5 après décision)** : `.signal-rows` (A : liste de lignes de signal compactes, liseré de la couleur du type, icône réduite `--icon-card-*-sm`) ; `.signal-card .key` / `.also` (B : ligne principale en `sm`, « Aussi : » en `xs` secondaire) ; `.headline` (C : phrase-titre en `xl` demi-gras, symboles de signal en ligne) ; `.signal-dis` (C : ligne `details`/`summary` de 44 px min., liseré de type, commande « Chiffres » / « Masquer » en couleur de lien, panneau qui reprend `.signal-line`) ; `.explore` / `.aside-c` (recherche + liens « Cartes les plus jouées ») ; `.visually-hidden` (titre lu par lecteur d'écran seulement). Aucune couleur ni paire de contraste nouvelle : symboles de signal sur `bg` et `surface-1` (sombre 7,31–9,66:1, clair 5,50–6,95:1), lien sur `surface-1` (8,19:1 / 8,86:1), texte secondaire sur `surface-1` (8,91:1 / 8,25:1), texte sur `info-bg` (13,36:1 / 15,66:1) : valeurs de `check-contrast.mjs`, 86 paires par thème, 0 sous le seuil.

Références « avant » (site réel v1.3, fixture, 360 px sauf mention, pleine page, thème sombre, icônes bloquées) : `docs/design/captures/reel-v1-3--s1--360.png`, `reel-v1-3--s1--1280.png`, `reel-v1-3--s1-sans-signal--360.png` (fixture J0 : trois « Aucun signal »), `reel-v1-3--s2--360.png`, `reel-v1-3--s3--360.png`.

Limite connue : dans `l76-entete--mobile.png`, le 4e cadre (clair, 320 px), hors du premier écran, n'est pas peint par la capture pleine page d'`iframe` ; la capture bureau montre les quatre cadres.

**Composants proposés (non appliqués, v1.5 après décision)** : `.signal-line` (ligne d'un segment dans une carte de signal regroupée, séparée par une bordure subtile), `.signals-columns` (trois listes en colonnes ≥ 60rem), `.search` (champ de recherche : gabarit de `select`, cible de 44 px, bouton `.btn` réservé jusqu'ici), `dd.kpi-num .kpi-rest` (suite de la valeur KPI en `xs`), `.note` sans italique, bouton de thème à largeur stable, `.brand` sans retour à la ligne dès 22,5rem, `--palette-teal-700` à `hsl(172 85% 22%)`.

## 7. Journal des modifications
| Version | Date | Changement | Raison | Décision liée |
|---------|------|------------|--------|---------------|
| 1.0 | 2026-11-17 | Création : tokens (thème sombre bleu nuit / bleu roi, accent jaune orangé, signaux, données), composants CSS, maquettes S1–S5, contrôle des contrastes ; application au site (global.css réécrit sur tokens, classes `signal-*`, `kpis`, `table-tall`, `banner error`) | Lot L60, demande de l'humain (ambiance sombre, dashboards) | D75 |
| 1.1 | 2026-11-17 | Thème clair (bloc `[data-theme='light']` + copie `@media (prefers-color-scheme: light)` sans JavaScript) ; nouveaux tokens `--color-accent-fill`, `--color-header-text`, `-text-muted`, `-accent`, `-focus`, `-border`, `-hover` et primitives `paper-*`, `ink-*`, `royal-550/600/650/100`, `amber-700`, `info-*`, `warn-*`, `error-*`, `teal-700`, `rose-700`, `violet-600`, `sky-700`, `mist-700` ; composant bouton de thème ; en-tête en grille (bouton à droite) ; bouton primaire et lien d'évitement sur `--color-accent-fill` ; `check-contrast.mjs` sur les deux thèmes ; `theme.ts` (choix du thème, scripts en ligne) ; étiquettes de courbes réduites au-delà de 36, 48 et 60rem (viewBox 300, 17 px à 1280 px) | Lot L63, demande de l'humain (thème clair + bascule) ; agrandissement des étiquettes après L62 | D77, D78, D79 |
| 1.2 | 2026-11-17 | Corrections de la QA L61, dans les deux thèmes : **B10** bande de `scroll-padding` des cadres de tableau (focus jamais sous la colonne ou l'en-tête collants) et `scroll-padding-block` de la page ; **B12** le focus ne change plus le rayon (`:where(a, summary, th button)`) ; **B13** `.link-row` (liens hors phrase de 44 px) ; **B14** tuiles KPI en requête de conteneur `page` en `em`, `overflow-wrap: break-word` sur la page ; **B15** `favicon.svg` + `favicon.ico` et `<link rel="icon">` ; **E10** tableaux en pleine largeur < 48rem, 1re colonne de carte fixe (`--table-first-card` 6.25rem), icône réduite au-dessus du nom (`--icon-card-*-sm`), cellules 4 / 8 px, libellés d'en-tête sur deux lignes ; **U2** `dd.kpi-num` ; **U3** `.cell-text`, `.table-signal-last` ; **U4** `.panel`, `.btn`, `.btn-primary` marqués non utilisés (réservés) ; **U1, U5** §6 et §2.3 complétés ; **R4** avertissement jaune citron (`yellow-300`, sombre) / olive foncé (`warn-800`, clair), `warn-bg` sombre en teinte 50, paires de distinction dans `check-contrast.mjs` ; R1 `.table-dates` ; R2 tableau de S2 sans défilement horizontal à 1280 px ; R5 note « faible confiance » en ligne | Rapport QA `docs/qa/DESIGN_SYSTEM_V1.md`, ouverture publique du 19/11 | D81 |
| 1.3 | 2026-11-17 | **Repli d'icône de carte** : `.card` en grille, icône et repli `::before` dans la même case (36×43, 48×58, 28×34), image opaque posée dessus, `img.is-broken` masquée ; script de `CardName.astro` (écouteur `error` en capture + rattrapage, couvre l'îlot de S2) ; tokens `--icon-fallback-stroke`, `--icon-fallback-inset(-lg, -sm)`, `--color-icon-fallback-bg/-border/-mark` ; paire silhouette / fond dans `check-contrast.mjs` (3,82:1 sombre, 4,40:1 clair) | Lot L73 : icône absente (`icon = null`) ou en échec → plus d'image cassée ni de décalage | D86 (2) |
| 1.4 | 2026-11-18 | Documentation seulement (aucun token ni composant du site modifié, D90 (3)) : § 6 bis « Maquettes » (maquettes L76 de S1, S1 jour d'ouverture, S2, S3, en-tête ; captures « avant » du site réel), renvoi à `docs/design/PARCOURS.md` ; composants proposés listés pour la v1.5 | Revue du parcours L76 | D90, D92 |
| 1.4.1 | 2026-11-18 | Documentation seulement (aucun token ni composant du site modifié, D90 (3)) : § 6 bis, maquettes et captures L77 des trois variantes de S1 (A, B, C) et du jour d'ouverture (B, C), deux thèmes ; composants proposés L77 listés pour la v1.5 | Refonte de l'accueil demandée par l'humain | D95 |
