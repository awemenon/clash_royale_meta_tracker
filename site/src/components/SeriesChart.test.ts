import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

// B11 (D78 (2)) : les décalages des étiquettes d'axe ont une seule source, `CHART.axis` de
// `src/config.ts`, que lisent aussi les tests de chevauchement (chart.test.ts). Le composant ne doit
// pas les recopier en littéraux.
const src = readFileSync(new URL('./SeriesChart.astro', import.meta.url), 'utf-8');
const markup = src.replace(/<style[\s\S]*?<\/style>/g, '');

describe('SeriesChart.astro : décalages des étiquettes lus dans CHART.axis (B11)', () => {
  it('étiquettes y à plot.left - CHART.axis.yLabelGap', () => {
    expect(markup).toMatch(/x=\{plot\.left - CHART\.axis\.yLabelGap\}/);
  });
  it('étiquettes x à plot.bottom + CHART.axis.xLabelOffset', () => {
    expect(markup).toMatch(/y=\{plot\.bottom \+ CHART\.axis\.xLabelOffset\}/);
  });
  it('aucun décalage horizontal ou vertical d’axe écrit en littéral', () => {
    expect(markup).not.toMatch(/plot\.left\s*[-+]\s*\d/);
    expect(markup).not.toMatch(/plot\.bottom\s*[-+]\s*\d/);
  });
});
