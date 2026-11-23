/**
 * Constantes du site qui ne sont pas des seuils de §10 (ceux-là sont lus dans le snapshot).
 * D58 : nom du site validé par l'humain.
 */
export const SITE_NAME = 'CR Meta Tracker';

/**
 * Thème d'affichage (GDD M45 (7), D79 (3)). Le script en ligne de `<head>` écrit ces valeurs en
 * littéraux ; un test vérifie qu'elles sont identiques. `SITE_THEME_STORAGE_KEY` est la seule clé
 * permise dans `localStorage` (§10.8 « Tiers », contrôlé par `scripts/check-dist.mjs`).
 */
export const SITE_THEME_STORAGE_KEY = 'theme';
export const SITE_THEME_VALUES = ['light', 'dark'] as const;
/** Thème sans choix mémorisé ni préférence système (D75). */
export const SITE_THEME_DEFAULT = 'dark';

/**
 * Accueil S1 (GDD M47, D96) : au plus ce nombre de lignes (carte, type) par type de signal. La
 * valeur publiée dans `thresholds.SITE_HOME_CARDS_PER_TYPE` prime ; celle-ci sert si le snapshot
 * (ancien) ne la porte pas. Doit égaler `tracker/config.py` (test `home.test.ts`).
 */
export const SITE_HOME_CARDS_PER_TYPE = 5;

/** Recherche de carte (GDD M48) : longueur maximale de `q` après nettoyage (propre au site). */
export const SITE_SEARCH_MAX_LENGTH = 40;

/** Courbes de S3 (dimensions du viewBox SVG, en unités utilisateur ; l'image s'adapte à la largeur). */
export const CHART = {
  /**
   * B9 : la police des étiquettes est fixée en unités SVG (`--chart-font-size` 12, `-sm` 11). À 360 px
   * le SVG est rendu sur ≈ 310 px : une largeur de 300 unités donne une échelle ≥ 1, donc des
   * étiquettes d'au moins 11 px (12,4 px les axes, 11,4 px « reset »).
   */
  width: 300,
  height: 180,
  /** Gauche : la plus longue étiquette d'axe y (« −100,0 pt », 56 unités mesurées) + `axis.yLabelGap`, avec réserve ; droite : demi-date « JJ/MM ». */
  margin: { top: 12, right: 20, bottom: 34, left: 68 },
  /**
   * Placement des étiquettes d'axe, lu par `SeriesChart.astro` (B11) : y à `plot.left - yLabelGap`,
   * x centrées à `plot.bottom + xLabelOffset`. `xLabelWidth` : largeur réservée à « JJ/MM » (35,4 unités
   * mesurées). Le premier jour est décalé de `plot.left` pour que sa date ne touche pas l'étiquette
   * de la graduation basse de l'axe y, de `labelGap` unités au moins (B9).
   */
  axis: { yLabelGap: 4, xLabelOffset: 16, xLabelWidth: 38, labelGap: 2 },
  yTicks: 4,
  xLabels: 4,
  pointRadius: 2.5,
  /** Marge au-dessus du maximum de l'axe (fraction de l'étendue). */
  headroom: 0.08,
  /** Demi-étendue de l'axe quand aucun point n'est affichable (fraction : 0,05 = 5 points). */
  emptyExtent: 0.05,
  /** Repère des jours partiels : texte, écart à la ligne et largeur réservée au texte (11 unités de police). */
  marker: { label: 'reset', gap: 3, labelWidth: 30 },
} as const;
