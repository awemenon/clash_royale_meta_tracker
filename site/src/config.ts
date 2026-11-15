/**
 * Constantes du site qui ne sont pas des seuils de §10 (ceux-là sont lus dans le snapshot).
 * D58 : nom du site validé par l'humain.
 */
export const SITE_NAME = 'CR Meta Tracker';

/** Courbes de S3 (dimensions du viewBox SVG, en unités utilisateur ; l'image s'adapte à la largeur). */
export const CHART = {
  width: 400,
  height: 220,
  margin: { top: 12, right: 22, bottom: 34, left: 56 },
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
