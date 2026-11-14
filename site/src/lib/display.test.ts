import { describe, expect, it } from 'vitest';
import { GLOBAL_REFERENCE, LOW_CONFIDENCE, referenceText, usageCell, winrateCell, wrRelCell } from './display';
import type { CardRow, WindowStats } from './types';

const N = ' ';

function row(over: Partial<CardRow> = {}): CardRow {
  return {
    card_id: 1, appearances: 120, mirror_appearances: 0, wins: 64, losses: 36, draws: 0, games_wr: 100,
    evo_appearances: 0, hero_appearances: 0, usage: 0.12, usage_ci: [0.1, 0.14], winrate: 0.64,
    winrate_ci: [0.5, 0.7], mirror_rate: 0, evo_share: 0, hero_share: 0, delta: null, rel_delta: null,
    winrate_delta: null, wr_rel: 0.08, wr_rel_ci: [0.037, 0.121], ref_c: 0.56, ref_stratified: true,
    display: { usage: 'ok', winrate: 'ok' }, ...over,
  };
}
const win = (over: Partial<WindowStats> = {}): WindowStats => ({
  decks: 1000, complete: true, days_used: 7, ref_wr: 0.55, ref_wr_ci: [0.54, 0.56], ref_games: 10000,
  ref_display: 'ok', unranked_share: 0.4, rows: [], ...over,
});

describe('M38 : décisions d’affichage lues dans le snapshot', () => {
  it('usage insuffisant → « volume insuffisant (n = …) »', () => {
    const cell = usageCell(row({ display: { usage: 'insufficient', winrate: 'hidden' } }), win({ decks: 199 }));
    expect(cell.main).toBe('—');
    expect(cell.note).toBe('volume insuffisant (n = 199)');
  });
  it('winrate masqué → « — » avec n, pour l’écart comme pour le brut', () => {
    const r = row({ games_wr: 99, display: { usage: 'ok', winrate: 'hidden' } });
    expect(wrRelCell({ ...r, display: r.display.winrate })).toEqual({ main: '—', detail: 'n = 99' });
    expect(winrateCell({ ...r, display: r.display.winrate })).toEqual({ main: '—', detail: 'n = 99' });
  });
  it('faible confiance marquée', () => {
    const r = row({ display: { usage: 'ok', winrate: 'low_confidence' } });
    expect(wrRelCell({ ...r, display: r.display.winrate }).note).toBe(LOW_CONFIDENCE);
    expect(winrateCell({ ...r, display: r.display.winrate }).note).toBe(LOW_CONFIDENCE);
  });
  it('écart affiché sans marque, avec intervalle signé ; « référence globale » en repli', () => {
    const r = row();
    expect(wrRelCell({ ...r, display: 'ok' })).toEqual({ main: `+8,0${N}pt`, detail: '[+3,7 ; +12,1]' });
    expect(wrRelCell({ ...r, display: 'ok', ref_stratified: false }).note).toBe(GLOBAL_REFERENCE);
  });
  it('écart pas encore publié (D56) → « — »', () => {
    expect(wrRelCell({ ...row({ wr_rel: null, wr_rel_ci: null }), display: 'ok' })).toEqual({ main: '—' });
  });
  it('référence du segment', () => {
    expect(referenceText(win())).toBe(`55,0${N}% [54,0 – 56,0] (n = 10${N}000)`);
    expect(referenceText(win({ ref_display: 'hidden' }))).toBe('— (non publiée)');
  });
});
