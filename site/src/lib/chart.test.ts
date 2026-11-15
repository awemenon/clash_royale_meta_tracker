import { describe, expect, it } from 'vitest';
import { bandPath, buildChart, linePath, niceTicks, runs, scale } from './chart';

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
