import { mkdirSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import {
  FIXTURE_DIR, historyDays, historyNoData, latestSnapshotFile, LEGACY_METHOD, locateData, readSeries, readSnapshot, seriesMethod,
  seriesPastOtherMethod, seriesSeasons, seriesUsable, signalHistory, snapshotFiles, snapshotMethod, validateSeries, validateSnapshot,
} from './data';
import { COLLECT_DIR, COLLECT_SNAPSHOT, J0_DIR, J0_SNAPSHOT } from './fixtures';
import { historyNoDataText } from './display';
import { daySignals } from './signals';

const daySignalsCount = (s: Parameters<typeof daySignals>[0]) => daySignals(s).length;

const TAG = /#[0289PYLQGRJCUV]{3,}/;
// La conformité complète à docs/snapshot.schema.json est vérifiée par tests/test_site_fixtures.py
// (jsonschema, côté Python) ; ici, la forme lue par le site.
const METHOD = 'player_weight_v1';
const ALL = [...snapshotFiles(COLLECT_DIR), ...snapshotFiles(J0_DIR)];

describe('données synthétiques aux schémas card_snapshot/1 et /2', () => {
  for (const path of ALL) {
    it(`${path} : forme, référentiel, invariants M33, aucun tag`, () => {
      const s = readSnapshot(path);
      // `/2` produit depuis L92 (D108) ; un fichier `/1` est gardé pour la lecture des anciens snapshots
      expect(s.schema).toBe(path.endsWith('2026-11-12.json') ? 'card_snapshot/1' : 'card_snapshot/2');
      if (s.schema === 'card_snapshot/2') {
        expect(s.thresholds.CARD_STATS_METHOD).toBe('player_weight_v1');
        expect(s.signal_readiness?.groups).toHaveProperty('anomaly');
      }
      expect(s.windows).toEqual(['1', '3', '7', '14', 'season']);
      expect(path.endsWith(`${s.D}.json`)).toBe(true);
      for (const seg of Object.values(s.segments)) {
        for (const w of s.windows) {
          const win = seg.windows[w]!;
          expect(win.reference).toHaveProperty('ref_wr');
          expect(win.totals).toHaveProperty('unranked_share');
          for (const r of win.cards) {
            expect(s.cards[String(r.card_id)]).toBeDefined();
            expect(Math.abs(r.wins + r.losses + r.draws + r.mirror_appearances - r.appearances)).toBeLessThanOrEqual(5e-6);
            if (r.display.winrate !== 'hidden') expect(r.wr_rel).not.toBeNull();
          }
        }
      }
      expect(TAG.test(readFileSync(path, 'utf-8'))).toBe(false);
    });
  }
  it('séries card_series/2 nommées par saison', () => {
    expect(seriesSeasons(COLLECT_DIR)).toEqual(['2026-10', '2026-11']);
    for (const season of seriesSeasons(COLLECT_DIR)) {
      const s = readSeries(join(COLLECT_DIR, 'site', `series-${season}.json`));
      expect(s.season_id).toBe(season);
      expect(s.schema).toBe('card_series/2');
      expect(s.cards.length).toBeGreaterThan(0);
    }
  });
  it('mode J0 : aucun signal', () => {
    expect(readSnapshot(J0_SNAPSHOT).signals).toEqual([]);
  });
  it('rejette une forme inconnue', () => {
    expect(() => validateSnapshot({ schema_version: 1 })).toThrow(/schema/);
    expect(() => validateSnapshot({ ...readSnapshot(COLLECT_SNAPSHOT), cards: [] })).toThrow(/cards/);
    expect(() => validateSnapshot(null)).toThrow();
    expect(() => validateSeries({ schema: 'card_snapshot/1' })).toThrow(/card_series/);
  });
});

describe('dossier de données du build', () => {
  it('SITE_DATA_DIR, puis ../data s’il a un snapshot, puis la fixture si SITE_ALLOW_FIXTURE=1', () => {
    const root = mkdtempSync(join(tmpdir(), 'site-'));
    const site = join(root, 'site');
    mkdirSync(site);
    expect(locateData(site, undefined, '1')).toEqual({ dir: resolve(site, FIXTURE_DIR), origin: 'fixture' });
    const dir = join(root, 'data', 'snapshots');
    mkdirSync(dir, { recursive: true });
    expect(locateData(site, undefined, '1').origin).toBe('fixture');
    for (const name of ['2026-11-19.json', '2026-11-20.json', 'notes.json']) writeFileSync(join(dir, name), '{}');
    expect(locateData(site, undefined)).toEqual({ dir: join(root, 'data'), origin: 'data' });
    expect(latestSnapshotFile(join(root, 'data'))).toBe(join(dir, '2026-11-20.json'));
    expect(locateData(site, 'x')).toEqual({ dir: resolve(site, 'x'), origin: 'env' });
  });
  it('D63 (2) : sans data/ ni SITE_ALLOW_FIXTURE=1, le build est refusé (production Vercel)', () => {
    const root = mkdtempSync(join(tmpdir(), 'site-'));
    const site = join(root, 'site');
    mkdirSync(site);
    expect(() => locateData(site, undefined)).toThrow(/build refusé.*SITE_ALLOW_FIXTURE=1/s);
    for (const value of ['', '0', 'true', 'yes']) expect(() => locateData(site, undefined, value)).toThrow(/build refusé/);
    // data/ présent mais sans snapshot : même refus.
    mkdirSync(join(root, 'data', 'snapshots'), { recursive: true });
    expect(() => locateData(site, undefined)).toThrow(/aucun snapshot/);
  });
  it('historique des signaux : 14 jours, du plus récent au plus ancien', () => {
    const h = signalHistory(COLLECT_DIR, '2026-11-20', METHOD);
    expect(h.length).toBeGreaterThan(readSnapshot(COLLECT_SNAPSHOT).signals.length);
    expect(h[0]!.day).toBe('2026-11-20');
    expect(h.at(-1)!.day < '2026-11-20').toBe(true);
    expect(signalHistory(COLLECT_DIR, '2026-11-20', METHOD, 1).every((x) => x.day === '2026-11-20')).toBe(true);
    expect(signalHistory(COLLECT_DIR, '2026-12-31', METHOD)).toEqual([]); // hors des 14 jours
  });
  it('B6 : historique S3 sans les signaux d’un jour invalide', () => {
    const dir = mkdtempSync(join(tmpdir(), 'site-hist-'));
    mkdirSync(join(dir, 'snapshots'));
    const snap = readSnapshot(COLLECT_SNAPSHOT);
    expect(snap.signals.length).toBeGreaterThan(0);
    writeFileSync(join(dir, 'snapshots', `${snap.D}.json`), JSON.stringify({ ...snap, day_valid: false, reasons: ['gap_too_long'] }));
    expect(signalHistory(dir, snap.D, METHOD)).toEqual([]);
  });
});

describe('M41 v2.13 : aucune série ni historique S3 ne mélange deux méthodes', () => {
  const current = readSnapshot(COLLECT_SNAPSHOT);
  const legacy = readSnapshot(`${COLLECT_DIR}/snapshots/2026-11-12.json`);
  it('méthode lue dans thresholds (snapshot) et card_stats_method (série) ; /1 = recent_cap_v1', () => {
    expect(snapshotMethod(current)).toBe(METHOD);
    expect(legacy.schema).toBe('card_snapshot/1');
    expect(snapshotMethod(legacy)).toBe(LEGACY_METHOD);
    expect(LEGACY_METHOD).toBe('recent_cap_v1');
    expect(seriesMethod(readSeries(`${COLLECT_DIR}/site/series-2026-11.json`))).toBe(METHOD);
    expect(seriesMethod({})).toBe(LEGACY_METHOD);
  });
  it('historique : le snapshot conservé d’une autre méthode est « pas de données », ses signaux sont ignorés', () => {
    const h = signalHistory(COLLECT_DIR, current.D, METHOD);
    expect(h.some((x) => x.day === legacy.D)).toBe(false);
    expect(new Set(h.map((x) => x.day))).toEqual(new Set(['2026-11-20', '2026-11-17']));
    const noData = historyNoData(COLLECT_DIR, current.D, METHOD);
    expect(noData).toContain(legacy.D);
    expect(noData).not.toContain('2026-11-17');
    expect(noData).not.toContain(current.D);
    expect(noData).toHaveLength(14 - 2);
    // à l'inverse, vu depuis la méthode recent_cap_v1, seul le 12/11 est utilisable
    expect(historyNoData(COLLECT_DIR, current.D, LEGACY_METHOD)).not.toContain(legacy.D);
    expect(historyNoData(COLLECT_DIR, current.D, LEGACY_METHOD)).toHaveLength(13);
  });
  it('snapshot conservé avec signaux mais d’une autre méthode : signaux exclus, jour « pas de données »', () => {
    const dir = mkdtempSync(join(tmpdir(), 'site-method-'));
    mkdirSync(join(dir, 'snapshots'));
    expect(daySignalsCount(current)).toBeGreaterThan(0);
    const other = { ...current, D: '2026-11-19', thresholds: { ...current.thresholds, CARD_STATS_METHOD: 'other_v0' } };
    writeFileSync(join(dir, 'snapshots', '2026-11-19.json'), JSON.stringify(other));
    writeFileSync(join(dir, 'snapshots', `${current.D}.json`), JSON.stringify(current));
    const h = signalHistory(dir, current.D, METHOD);
    expect(h).toHaveLength(daySignalsCount(current));
    expect(h.every((x) => x.day === current.D)).toBe(true);
    expect(historyNoData(dir, current.D, METHOD)).toContain('2026-11-19');
    expect(signalHistory(dir, current.D, 'other_v0').every((x) => x.day === '2026-11-19')).toBe(true);
  });
  it('un jour sans snapshot est aussi « pas de données » ; 14 jours, du plus récent au plus ancien', () => {
    expect(historyDays('2026-11-20')).toHaveLength(14);
    expect(historyDays('2026-11-20')[0]).toBe('2026-11-20');
    expect(historyDays('2026-11-20').at(-1)).toBe('2026-11-07');
    expect(historyDays('2026-03-01', 2)).toEqual(['2026-03-01', '2026-02-28']);
    expect(historyNoData(COLLECT_DIR, current.D, METHOD)).toContain('2026-11-19');
  });
  it('série de la saison du jour d’une autre méthode → non montrée ; saison passée → sa propre méthode', () => {
    const series = readSeries(`${COLLECT_DIR}/site/series-2026-11.json`);
    expect(series.season_id).toBe(current.season_id);
    expect(seriesUsable(series, current)).toBe(true);
    expect(seriesUsable({ ...series, card_stats_method: LEGACY_METHOD }, current)).toBe(false);
    const { card_stats_method: _, ...v1 } = series;
    expect(seriesUsable(v1, current)).toBe(false);
    expect(seriesUsable(v1, legacy)).toBe(true);
    const past = readSeries(`${COLLECT_DIR}/site/series-2026-10.json`);
    expect(seriesUsable({ ...past, card_stats_method: LEGACY_METHOD }, current)).toBe(true);
  });
  it('Q54 (b), D115 : seule une saison passée d’une autre méthode est nommée ; H2 ne vaut que pour la saison du jour', () => {
    const series = readSeries(`${COLLECT_DIR}/site/series-2026-11.json`);
    const past = readSeries(`${COLLECT_DIR}/site/series-2026-10.json`);
    expect(seriesPastOtherMethod(past, current)).toBe(false);
    expect(seriesPastOtherMethod({ ...past, card_stats_method: LEGACY_METHOD }, current)).toBe(true);
    // saison du jour d'une autre méthode : H2 (non tracée), pas la phrase de Q54
    expect(seriesPastOtherMethod({ ...series, card_stats_method: LEGACY_METHOD }, current)).toBe(false);
    expect(seriesUsable({ ...series, card_stats_method: LEGACY_METHOD }, current)).toBe(false);
  });
  it('H1 sur les données collectées : plages chronologiques (12/11 d’une autre méthode compté comme manquant)', () => {
    expect(historyNoDataText(historyNoData(COLLECT_DIR, current.D, METHOD))).toBe(
      'Pas de données : du 07/11/2026 au 16/11/2026, du 18/11/2026 au 19/11/2026.',
    );
  });
});
