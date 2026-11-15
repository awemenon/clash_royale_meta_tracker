import { describe, expect, it } from 'vitest';
import { readSnapshot } from './data';
import { COLLECT_SNAPSHOT } from './fixtures';
import { defaultView, parseView, viewQuery } from './view';

const s = readSnapshot(COLLECT_SNAPSHOT);

describe('vue portée par l’URL', () => {
  it('défauts lus dans le snapshot : Top 1000, 7 j, usage décroissant', () => {
    expect(defaultView(s)).toEqual({ segment: '1000', window: '7', sort: 'usage', order: 'desc', signal: null });
    expect(viewQuery(defaultView(s), s)).toBe('');
  });
  it('lecture et URL rejouable', () => {
    const v = parseView('?segment=100&window=season&sort=wr_rel&order=asc&signal=RISING', s);
    expect(v).toEqual({ segment: '100', window: 'season', sort: 'wr_rel', order: 'asc', signal: 'RISING' });
    expect(parseView(viewQuery(v, s), s)).toEqual(v);
  });
  it('valeurs inconnues → défaut', () => {
    expect(parseView('?segment=42&window=9&sort=x&order=up&signal=BOOM', s)).toEqual(defaultView(s));
  });
});
