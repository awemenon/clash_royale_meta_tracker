/**
 * Courbes SVG de S3, générées au build sans bibliothèque. Fonctions pures : elles placent des
 * valeurs déjà publiées par `tracker.analyze` sur un repère (échelles, graduations, tracés) et ne
 * calculent aucune métrique. Une valeur `null` n'est jamais tracée : la courbe s'interrompt.
 */
import { CHART } from '../config';
import type { Interval } from './types';

export interface ChartSeries {
  key: string;
  values: (number | null)[];
  /** Bande d'incertitude (Wilson), tracée aux mêmes jours que la valeur. */
  band?: (Interval | null)[];
  dashed?: boolean;
}

export interface ChartInput {
  days: string[]; // abscisses (AAAA-MM-JJ), une par jour de la saison
  series: ChartSeries[];
  markers?: number[]; // indices des jours partiels (reset)
  /** Axe centré sur 0, avec la ligne 0 (écart à la référence). Sinon l'axe part de 0. */
  centered?: boolean;
  format: (value: number) => string;
  dayLabel: (day: string) => string;
}

export interface ChartModel {
  width: number;
  height: number;
  plot: { left: number; right: number; top: number; bottom: number };
  yTicks: { y: number; label: string }[];
  xLabels: { x: number; label: string }[];
  bands: { key: string; d: string }[];
  lines: { key: string; d: string; dashed: boolean; points: { cx: number; cy: number }[] }[];
  /** Repères (reset) : le texte passe à gauche de la ligne s'il sortirait du cadre à droite (B4). */
  markers: { x: number; day: string; label: string; labelX: number; anchor: 'start' | 'end' }[];
  zeroY: number | null;
  plotted: number; // nombre de points tracés (toutes séries)
}

export function scale(d0: number, d1: number, r0: number, r1: number): (v: number) => number {
  if (d1 === d0) return () => (r0 + r1) / 2;
  return (v) => r0 + ((v - d0) / (d1 - d0)) * (r1 - r0);
}

/** Pas « rond » (1, 2, 2,5 ou 5 × 10^k) pour environ `count` intervalles. */
export function niceStep(range: number, count: number): number {
  if (!(range > 0) || count < 1) return 1;
  const raw = range / count;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const m = raw / mag;
  const nice = m <= 1 ? 1 : m <= 2 ? 2 : m <= 2.5 ? 2.5 : m <= 5 ? 5 : 10;
  return nice * mag;
}

/** Graduations couvrant `[min, max]`, multiples du pas, bornes comprises. */
export function niceTicks(min: number, max: number, count: number): number[] {
  const step = niceStep(max - min, count);
  const start = Math.floor(min / step + 1e-9) * step;
  const end = Math.ceil(max / step - 1e-9) * step;
  const ticks: number[] = [];
  for (let k = 0; start + k * step <= end + step * 1e-9; k += 1) ticks.push(Number((start + k * step).toPrecision(12)) + 0);
  return ticks;
}

/** Suites d'indices consécutifs où `defined(i)` est vrai. */
export function runs(length: number, defined: (i: number) => boolean): number[][] {
  const out: number[][] = [];
  let current: number[] = [];
  for (let i = 0; i < length; i += 1) {
    if (defined(i)) current.push(i);
    else if (current.length) {
      out.push(current);
      current = [];
    }
  }
  if (current.length) out.push(current);
  return out;
}

const f = (v: number) => Number(v.toFixed(1)).toString();

export function linePath(xs: number[], ys: (number | null)[]): string {
  return runs(ys.length, (i) => ys[i] !== null)
    .map((run) => run.map((i, k) => `${k ? 'L' : 'M'}${f(xs[i]!)} ${f(ys[i]!)}`).join(''))
    .join('');
}

/** Polygones de bande : bord haut de gauche à droite, puis bord bas de droite à gauche. */
export function bandPath(xs: number[], lo: (number | null)[], hi: (number | null)[]): string {
  return runs(lo.length, (i) => lo[i] !== null && hi[i] !== null)
    .map((run) => {
      const top = run.map((i, k) => `${k ? 'L' : 'M'}${f(xs[i]!)} ${f(hi[i]!)}`).join('');
      const bottom = [...run].reverse().map((i) => `L${f(xs[i]!)} ${f(lo[i]!)}`).join('');
      return `${top}${bottom}Z`;
    })
    .join('');
}

/** Repère vertical d'un jour partiel, avec son étiquette tenue dans le cadre `[0, width]` (B4). */
export function markerOf(x: number, day: string, width: number): ChartModel['markers'][number] {
  const { label, gap, labelWidth } = CHART.marker;
  const fitsRight = x + gap + labelWidth <= width;
  return {
    x: Number(f(x)), day, label,
    labelX: Number(f(fitsRight ? x + gap : x - gap)),
    anchor: fitsRight ? 'start' : 'end',
  };
}

/**
 * Retrait du premier jour par rapport à `plot.left` (B9) : la date centrée sous ce jour commence
 * `labelGap` unités à droite de l'étiquette de la graduation basse de l'axe y (alignée à droite sur
 * `plot.left - yLabelGap`), qu'elle chevaucherait sinon en hauteur.
 */
export function xInset(): number {
  const { xLabelWidth, yLabelGap, labelGap } = CHART.axis;
  return Math.max(0, xLabelWidth / 2 - yLabelGap + labelGap);
}

export function buildChart(input: ChartInput): ChartModel {
  const { width, height, margin } = CHART;
  const plot = { left: margin.left, right: width - margin.right, top: margin.top, bottom: height - margin.bottom };
  const n = input.days.length;
  const sx = scale(0, Math.max(1, n - 1), plot.left + xInset(), plot.right);
  const xs = input.days.map((_, i) => sx(i));
  // Une bande n'est tracée qu'aux jours où la valeur l'est.
  const series = input.series.map((s) => ({
    ...s,
    band: s.band?.map((b, i) => (s.values[i] === null ? null : b)),
  }));
  const extent: number[] = [];
  for (const s of series) {
    for (const v of s.values) if (v !== null) extent.push(v);
    for (const b of s.band ?? []) if (b) extent.push(b[0], b[1]);
  }
  let min: number;
  let max: number;
  if (input.centered) {
    const m = Math.max(0, ...extent.map(Math.abs)) * (1 + CHART.headroom);
    [min, max] = m > 0 ? [-m, m] : [-CHART.emptyExtent, CHART.emptyExtent];
  } else {
    min = 0;
    max = Math.max(0, ...extent) * (1 + CHART.headroom);
    if (!(max > 0)) max = CHART.emptyExtent;
  }
  const ticks = niceTicks(min, max, CHART.yTicks);
  const sy = scale(ticks[0]!, ticks.at(-1)!, plot.bottom, plot.top);
  const yOf = (v: number | null) => (v === null ? null : sy(v));
  const step = Math.max(1, Math.ceil((n - 1) / Math.max(1, CHART.xLabels - 1)));
  const xIdx = n ? [...new Set([...Array.from({ length: Math.ceil(n / step) }, (_, k) => k * step).filter((i) => i < n), n - 1])] : [];
  let plotted = 0;
  const lines = series.map((s) => {
    const ys = s.values.map(yOf);
    const points = ys.flatMap((y, i) => (y === null ? [] : [{ cx: Number(f(xs[i]!)), cy: Number(f(y)) }]));
    plotted += points.length;
    return { key: s.key, d: linePath(xs, ys), dashed: !!s.dashed, points };
  });
  const bands = series.filter((s) => s.band).map((s) => ({
    key: s.key,
    d: bandPath(xs, s.band!.map((b) => (b ? sy(b[0]) : null)), s.band!.map((b) => (b ? sy(b[1]) : null))),
  }));
  return {
    width, height, plot,
    yTicks: ticks.map((t) => ({ y: Number(f(sy(t))), label: input.format(t) })),
    xLabels: xIdx.map((i) => ({ x: Number(f(xs[i]!)), label: input.dayLabel(input.days[i]!) })),
    bands, lines,
    markers: (input.markers ?? []).map((i) => markerOf(xs[i]!, input.days[i]!, width)),
    zeroY: input.centered ? Number(f(sy(0))) : null,
    plotted,
  };
}
