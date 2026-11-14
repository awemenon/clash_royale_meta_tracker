import { describe, expect, it } from 'vitest';
import { cardDays, endpoints, partialDays, usagePoints, wrRelPoints } from './cardseries';
import { readSeries } from './data';

const series = readSeries('test/fixtures/collect/site/series-2026-11.json');
const HOG = 26000021;
const mine = series.cards.filter((c) => c.card_id === HOG);

describe('S3 : points tracés', () => {
  const cd = cardDays(series, mine, '1000');
  it('alignés sur les jours de la saison', () => {
    expect(cd.rows).toHaveLength(series.days.length);
    expect(partialDays(cd)).toEqual([0]); // 2026-11-02, jour du reset
  });
  it('jour invalide : aucun point (usage ni écart)', () => {
    const i = series.days.findIndex((d) => !d.valid);
    expect(i).toBeGreaterThan(0);
    expect(cd.rows[i]).not.toBeNull();
    expect(usagePoints(cd).values[i]).toBeNull();
    expect(wrRelPoints(cd).values[i]).toBeNull();
  });
  it('usage 7 j vide tant que la fenêtre glissante est incomplète', () => {
    const { rolling } = usagePoints(cd);
    expect(rolling.slice(0, 6).every((v) => v === null)).toBe(true);
    expect(rolling.some((v) => v !== null)).toBe(true);
  });
  it('aucun point sous WINRATE_MIN_GAMES ni sous USAGE_MIN_DECKS (Top 100, 1 jour)', () => {
    const top = cardDays(series, mine, '100');
    const u = usagePoints(top);
    const r = wrRelPoints(top);
    top.rows.forEach((row, i) => {
      if (row && row.display.usage !== 'shown') expect(u.values[i]).toBeNull();
      if (row && row.display.winrate === 'hidden') expect(r.values[i]).toBeNull();
    });
    expect(top.rows.some((row) => row?.display.usage === 'insufficient')).toBe(true); // jours < 200 decks
  });
  it('résumé : premier et dernier point', () => {
    const e = endpoints(series.days, usagePoints(cd).values)!;
    expect(e.first[0]).toBe('2026-11-02');
    expect(e.last[0]).toBe(series.until);
    expect(endpoints(series.days, [null])).toBeNull();
  });
});
