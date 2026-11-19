import { describe, expect, it } from 'vitest';
import {
  GLOBAL_REFERENCE, historyNoDataText, LOW_CONFIDENCE, METHOD_NAMES, referenceText, seasonMethodText, SERIES_OTHER_METHOD_TEXT, unrankedText, usageCell,
  windowStatus, windowStatusLine, winrateCell, wrRelCell,
} from './display';
import type { CardRow, Reference, WindowStats } from './types';

const N = '\u202f';
/** Texte de la spec (espaces normales autour de « = ») : seul U+00A0 est ramené à une espace. */
const spec = (text: string | undefined) => text?.replace(/\u00a0/g, ' ');
/** « n = » doit être insécable : U+00A0 de part et d'autre du « = », jamais une espace normale. */
const unbreakable = (text: string | undefined) => {
  expect(text).toMatch(/n\u00a0=\u00a0/);
  expect(text).not.toMatch(/n =|= \d/);
};

function row(over: Partial<CardRow> = {}): CardRow {
  return {
    card_id: 1, appearances: 120, mirror_appearances: 0, wins: 64, losses: 36, draws: 0, wins_opp_out: 40,
    losses_opp_out: 20, evo_appearances: 0, hero_appearances: 0, variant_known: 120, decks: 1000, games_wr: 100,
    usage: 0.12, usage_ci: [0.1, 0.14], winrate: 0.64, winrate_ci: [0.5, 0.7], g_in: 40, g_out: 60,
    winrate_in: 0.6, winrate_in_ci: [0.45, 0.74], mirror_rate: 0, evo_share: 0, hero_share: 0,
    delta: null, rel_delta: null, winrate_delta: null, wr_rel_delta: null, wr_rel: 0.08, wr_rel_ci: [0.037, 0.121],
    ref_c: 0.56, ref_stratified: true, display: { usage: 'shown', winrate: 'shown', winrate_in: 'hidden' }, ...over,
  };
}
const ref = (over: Partial<Reference> = {}): Reference => ({
  ref_wr: 0.55, ref_wr_n: 10000, ref_wr_ci: [0.54, 0.56], ref_wr_in: 0.5, ref_wr_in_n: 4000, ref_wr_in_ci: [0.48, 0.52],
  ref_wr_out: 0.6, ref_wr_out_n: 6000, ref_wr_out_ci: [0.59, 0.61], stratified: true, display: 'shown', ...over,
});
const win = (decks = 1000, over: Partial<WindowStats['window']> = {}): WindowStats => ({
  window: { length: 7, start: '2026-11-14', end: '2026-11-20', complete: true, days_used: 7, days_invalid: [], ...over },
  totals: {
    decks, sides_raw: decks, sides_unranked: 400, wins: 0, losses: 0, draws: 0, wins_opp_out: 0, losses_opp_out: 0,
    variant_known: 0, unranked_share: 0.4, weight_removed_share: 0,
  },
  reference: ref(), cards: [],
});

describe('M38 : décisions d’affichage lues dans le snapshot', () => {
  it('usage insuffisant → « volume insuffisant (n = …) »', () => {
    const cell = usageCell(row({ display: { usage: 'insufficient', winrate: 'hidden', winrate_in: 'hidden' } }), win(199));
    expect(cell.main).toBe('—');
    expect(spec(cell.note)).toBe('volume insuffisant (n = 199)');
    unbreakable(cell.note);
  });
  it('winrate masqué → « — » avec n, pour l’écart comme pour le brut', () => {
    const r = row({ games_wr: 99, display: { usage: 'shown', winrate: 'hidden', winrate_in: 'hidden' } });
    for (const cell of [wrRelCell({ ...r, display: r.display.winrate }), winrateCell({ ...r, display: r.display.winrate })]) {
      expect({ ...cell, detail: spec(cell.detail) }).toEqual({ main: '—', detail: 'n = 99' });
      unbreakable(cell.detail);
    }
  });
  it('faible confiance marquée', () => {
    const r = row();
    expect(wrRelCell({ ...r, display: 'low_confidence' }).note).toBe(LOW_CONFIDENCE);
    expect(winrateCell({ ...r, display: 'low_confidence' }).note).toBe(LOW_CONFIDENCE);
  });
  it('écart « +8,0 pt [+3,7 ; +12,1] » (carte A du §10.7) ; « référence globale » en repli', () => {
    const r = row();
    expect(wrRelCell({ ...r, display: 'shown' })).toEqual({ main: `+8,0${N}pt`, detail: '[+3,7 ; +12,1]' });
    expect(wrRelCell({ ...r, display: 'shown', ref_stratified: false }).note).toBe(GLOBAL_REFERENCE);
    expect(wrRelCell({ ...row({ wr_rel: null, wr_rel_ci: null }), display: 'shown' })).toEqual({ main: '—' });
  });
  it('référence du segment (M43) et part hors segment (M33)', () => {
    expect(spec(referenceText(ref()))).toBe(`55,0${N}% [54,0 – 56,0] (n = 10${N}000)`);
    expect(spec(referenceText(ref({ display: 'low_confidence' })))).toBe(`55,0${N}% [54,0 – 56,0] (n = 10${N}000, faible confiance)`);
    expect(spec(referenceText(ref({ display: 'hidden', ref_wr_n: 42 })))).toBe('— (non publiée, n = 42)');
    for (const r of [ref(), ref({ display: 'low_confidence' }), ref({ display: 'hidden', ref_wr_n: 42 })]) unbreakable(referenceText(r));
    expect(unrankedText(win())).toBe(`40,0${N}% des decks face à un adversaire hors segment`);
  });
  it('§10.8 v2.13 : comptes pondérés tronqués dans « n = … » (usage, winrate, référence)', () => {
    const insufficient = usageCell(row({ display: { usage: 'insufficient', winrate: 'hidden', winrate_in: 'hidden' } }), win(199.6));
    expect(spec(insufficient.note)).toBe('volume insuffisant (n = 199)');
    const r = row({ games_wr: 0.25, display: { usage: 'shown', winrate: 'hidden', winrate_in: 'hidden' } });
    // v2.15 (E4) : un n seul entre 0 et 1 s'écrit « n < 1 », jamais « n = < 1 »
    expect(spec(wrRelCell({ ...r, display: r.display.winrate }).detail)).toBe('n < 1');
    expect(spec(winrateCell({ ...r, display: r.display.winrate }).detail)).toBe('n < 1');
    expect(spec(winrateCell({ ...r, games_wr: 0, display: r.display.winrate }).detail)).toBe('n = 0');
    expect(spec(referenceText(ref({ ref_wr_n: 10552.999999 })))).toBe(`55,0${N}% [54,0 – 56,0] (n = 10${N}552)`);
    expect(spec(referenceText(ref({ display: 'hidden', ref_wr_n: 41.9 })))).toBe('— (non publiée, n = 41)');
  });
  it('statut de fenêtre (M35)', () => {
    expect(windowStatus(win())).toBe('complète (7 jours)');
    expect(windowStatus(win(1000, { complete: false, days_used: 2 }))).toBe('incomplète (2 jours disponibles)');
    expect(windowStatus(win(1000, { days_used: 6, days_invalid: ['2026-11-15'] }))).toBe(
      'complète (6 jours), 1 jour invalide exclu (15/11/2026)',
    );
  });
  it('E6 : S1 affiche toujours le statut de la fenêtre (texte commun M35)', () => {
    expect(windowStatusLine(win())).toBe('Fenêtre : complète (7 jours)');
    expect(windowStatusLine(win(1000, { complete: false, days_used: 1 }))).toBe('Fenêtre : incomplète (1 jour disponible)');
  });
});

describe('§10.8 v2.15 (E4) : « n < 1 » pour un n seul (critère Affichage M38)', () => {
  it('games_wr 0,47619 sous le seuil → « — » suivi de « n < 1 » ; decks 0,25 → « volume insuffisant (n < 1) »', () => {
    const r = row({ games_wr: 0.47619, display: { usage: 'shown', winrate: 'hidden', winrate_in: 'hidden' } });
    const cell = winrateCell({ ...r, display: r.display.winrate });
    expect(cell.main).toBe('—');
    expect(spec(cell.detail)).toBe('n < 1');
    expect(cell.detail).toBe('n\u00a0<\u00a01');
    const insufficient = usageCell(row({ display: { usage: 'insufficient', winrate: 'hidden', winrate_in: 'hidden' } }), win(0.25));
    expect(spec(insufficient.note)).toBe('volume insuffisant (n < 1)');
    expect(spec(referenceText(ref({ display: 'hidden', ref_wr_n: 0.5 })))).toBe('— (non publiée, n < 1)');
  });
});

describe('S3 v2.15 : textes exacts H1 et H2', () => {
  it('H1 : jours manquants regroupés en plages (exemples de la spec)', () => {
    expect(historyNoDataText(['2026-11-17'])).toBe('Pas de données : 17/11/2026.');
    const days = ['2026-11-17', ...Array.from({ length: 10 }, (_, i) => `2026-11-${String(15 - i).padStart(2, '0')}`)];
    expect(historyNoDataText(days)).toBe('Pas de données : du 06/11/2026 au 15/11/2026, 17/11/2026.');
  });
  it('H1 omise si aucun jour ne manque', () => {
    expect(historyNoDataText([])).toBeNull();
  });
  it('H2 inchangé', () => {
    expect(SERIES_OTHER_METHOD_TEXT).toBe(
      'Pas de données : la série de cette saison a été calculée avec une autre méthode de comptage que les chiffres du jour.',
    );
  });
});

describe('Q54 (b), D115 : phrase provisoire qui nomme la méthode d’une saison passée', () => {
  it('méthode connue : nom lisible et clé ; inconnue : clé seule', () => {
    expect(seasonMethodText('recent_cap_v1')).toBe(
      `Méthode de comptage de cette saison : ${METHOD_NAMES.recent_cap_v1} (\`recent_cap_v1\`), différente de celle des chiffres du jour.`,
    );
    expect(seasonMethodText('player_weight_v1')).toBe(
      'Méthode de comptage de cette saison : pondération par joueur (`player_weight_v1`), différente de celle des chiffres du jour.',
    );
    expect(seasonMethodText('other_v0')).toBe('Méthode de comptage de cette saison : `other_v0`, différente de celle des chiffres du jour.');
  });
  it('les noms ne réutilisent pas les textes de l’ancienne méthode (check:dist)', () => {
    for (const name of Object.values(METHOD_NAMES)) expect(name).not.toMatch(/plafond|les plus récents/i);
  });
});
