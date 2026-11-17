import { describe, expect, it } from 'vitest';
import { CHART } from '../config';
import { bandPath, buildChart, linePath, markerOf, niceTicks, runs, scale, xInset, type ChartModel } from './chart';
import { day, pct, points } from './format';

const days = ['2026-11-02', '2026-11-03', '2026-11-04', '2026-11-05'];
const base = { days, format: (v: number) => String(v), dayLabel: (d: string) => d.slice(8) };

describe('courbes SVG de S3', () => {
  it('échelle linéaire et graduations rondes', () => {
    expect(scale(0, 10, 0, 100)(5)).toBe(50);
    expect(niceTicks(0, 0.23, 4)).toEqual([0, 0.1, 0.2, 0.3]);
    expect(niceTicks(-0.03, 0.03, 4)).toEqual([-0.04, -0.02, 0, 0.02, 0.04]);
  });
  it('une valeur vide interrompt la courbe et sa bande', () => {
    expect(runs(5, (i) => i !== 2)).toEqual([[0, 1], [3, 4]]);
    expect(linePath([0, 10, 20], [5, null, 7])).toBe('M0 5M20 7');
    expect(bandPath([0, 10], [1, 2], [3, 4])).toBe('M0 3L10 4L10 2L0 1Z');
  });
  it('aucun point pour une valeur vide ; bande masquée là où la valeur l’est', () => {
    const m = buildChart({
      ...base,
      series: [{ key: 'u', values: [0.1, null, 0.12, 0.2], band: [[0.08, 0.12], [0.1, 0.3], [0.1, 0.14], [0.18, 0.22]] }],
      markers: [0],
    });
    expect(m.plotted).toBe(3);
    expect(m.lines[0]!.d.match(/M/g)).toHaveLength(2);
    expect(m.bands[0]!.d.match(/Z/g)).toHaveLength(2);
    expect(m.markers).toHaveLength(1);
    expect(m.yTicks[0]!.label).toBe('0'); // axe d'usage partant de 0
    expect(m.zeroY).toBeNull();
  });
  it('B4 : étiquette « reset » tenue dans le cadre, à gauche de la ligne au bord droit', () => {
    const { gap, labelWidth } = CHART.marker;
    const m = buildChart({ ...base, series: [{ key: 'u', values: [0.1, 0.1, 0.1, 0.1] }], markers: [0, 3] });
    const [first, last] = m.markers;
    expect(first!.anchor).toBe('start');
    expect(first!.labelX + labelWidth).toBeLessThanOrEqual(m.width);
    expect(last!.x).toBe(m.plot.right);
    expect(last!.anchor).toBe('end');
    expect(last!.labelX).toBe(m.plot.right - gap);
    expect(last!.labelX - labelWidth).toBeGreaterThanOrEqual(0);
    expect(markerOf(m.width - gap - labelWidth, 'd', m.width).anchor).toBe('start');
    expect(markerOf(m.width - gap - labelWidth + 0.5, 'd', m.width).anchor).toBe('end');
    expect(first!.label).toBe('reset');
  });
  it('axe centré sur 0 pour l’écart, avec la ligne 0', () => {
    const m = buildChart({ ...base, centered: true, series: [{ key: 'r', values: [0.01, -0.02, null, null] }] });
    const labels = m.yTicks.map((t) => Number(t.label));
    expect(Math.min(...labels)).toBe(-Math.max(...labels));
    expect(m.zeroY).toBeCloseTo((m.plot.top + m.plot.bottom) / 2, 0);
  });
  it('série vide : rien de tracé', () => {
    const m = buildChart({ ...base, series: [{ key: 'u', values: [null, null, null, null] }] });
    expect(m.plotted).toBe(0);
    expect(m.lines[0]!.d).toBe('');
  });
});

/**
 * B9 : métrique de police des étiquettes, relevée sous Chromium (Inter, chiffres tabulaires) puis
 * majorée : chiffres et signes 0,65 em, autres caractères 0,5 em ; boîte de 0,95 em au-dessus de la
 * ligne de base et 0,25 em en dessous. Décalages du texte : ceux de `SeriesChart.astro`.
 */
const AXIS_FONT = 12; // --chart-font-size, unités SVG
const MARKER_FONT = 11; // --chart-font-size-sm
const NARROW_SVG_PX = 310; // largeur rendue du SVG à 360 px (mesurée)
const MIN_PX = 11;
const textWidth = (s: string, em: number) => [...s].reduce((w, ch) => w + (/[0-9+−-]/.test(ch) ? 0.65 : 0.5) * em, 0);
type Box = { l: number; r: number; t: number; b: number; s: string };
const box = (s: string, x: number, baseline: number, anchor: 'start' | 'middle' | 'end', em = AXIS_FONT): Box => {
  const w = textWidth(s, em);
  const l = anchor === 'start' ? x : anchor === 'middle' ? x - w / 2 : x - w;
  return { l, r: l + w, t: baseline - 0.95 * em, b: baseline + 0.25 * em, s };
};
const overlap = (a: Box, c: Box) => a.l < c.r && c.l < a.r && a.t < c.b && c.t < a.b;
function labelBoxes(m: ChartModel): Box[] {
  const { yLabelGap, xLabelOffset } = CHART.axis;
  return [
    ...m.yTicks.map((t) => box(t.label, m.plot.left - yLabelGap, t.y + 4, 'end')),
    ...m.xLabels.map((l) => box(l.label, l.x, m.plot.bottom + xLabelOffset, 'middle')),
  ];
}
const shortDay = (d: string) => day(d).slice(0, 5);
const season = Array.from({ length: 28 }, (_, i) => `2026-11-${String(i + 1).padStart(2, '0')}`);

describe('B9 : étiquettes d’axe lisibles à 360 px et sans chevauchement', () => {
  it('à 360 px, toutes les étiquettes sont rendues à 11 px au moins', () => {
    expect((AXIS_FONT * NARROW_SVG_PX) / CHART.width).toBeGreaterThanOrEqual(MIN_PX);
    expect((MARKER_FONT * NARROW_SVG_PX) / CHART.width).toBeGreaterThanOrEqual(MIN_PX);
  });
  it('xInset : la première date commence à droite des étiquettes de l’axe y', () => {
    const { xLabelWidth, yLabelGap, labelGap } = CHART.axis;
    expect(xInset()).toBe(xLabelWidth / 2 - yLabelGap + labelGap);
    expect(textWidth('02/11', AXIS_FONT)).toBeLessThanOrEqual(xLabelWidth + 1);
  });
  const cases: [string, Parameters<typeof buildChart>[0]][] = [
    ['usage jusqu’à 100 %', { days: season, format: pct, dayLabel: shortDay, series: [{ key: 'u', values: season.map((_, i) => (i === 3 ? 1 : 0.02)) }] }],
    ['usage faible', { days: season, format: pct, dayLabel: shortDay, series: [{ key: 'u', values: season.map(() => 0.004) }] }],
    ['écart ±55 pt', { days: season, centered: true, format: points, dayLabel: shortDay, series: [{ key: 'r', values: season.map((_, i) => (i % 2 ? 0.55 : -0.55)) }] }],
    ['écart −15 pt', { days: season, centered: true, format: points, dayLabel: shortDay, series: [{ key: 'r', values: season.map(() => -0.15) }] }],
    ['saison de 2 jours', { days: season.slice(0, 2), format: pct, dayLabel: shortDay, series: [{ key: 'u', values: [0.3, 0.31] }] }],
  ];
  it.each(cases)('%s : étiquettes dans le cadre, aucune ne se chevauche', (_, input) => {
    const m = buildChart(input);
    const boxes = labelBoxes(m);
    for (const b of boxes) {
      expect(b.l, b.s).toBeGreaterThanOrEqual(0);
      expect(b.r, b.s).toBeLessThanOrEqual(m.width);
      expect(b.b, b.s).toBeLessThanOrEqual(m.height);
    }
    for (let i = 0; i < boxes.length; i += 1) {
      for (let j = i + 1; j < boxes.length; j += 1) expect(overlap(boxes[i]!, boxes[j]!), `${boxes[i]!.s} / ${boxes[j]!.s}`).toBe(false);
    }
  });
  it('la date du premier jour et l’étiquette basse de l’axe y sont séparées d’au moins labelGap', () => {
    const m = buildChart(cases[2]![1]);
    const [y0] = labelBoxes(m).filter((b) => b.s === m.yTicks[0]!.label);
    const x0 = box(m.xLabels[0]!.label, m.xLabels[0]!.x, m.plot.bottom + CHART.axis.xLabelOffset, 'middle');
    expect(x0.l - y0!.r).toBeGreaterThanOrEqual(CHART.axis.labelGap);
    expect(m.xLabels[0]!.x).toBe(m.plot.left + xInset());
    expect(m.xLabels.at(-1)!.x).toBe(m.plot.right);
  });
});
