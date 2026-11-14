import { mkdirSync, mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import { FIXTURE_SNAPSHOT, locateSnapshot, readSnapshot, validateSnapshot } from './data';

const FIXTURES = ['test/fixtures/snapshot-j0.json', 'test/fixtures/snapshot-collect.json'];
const TAG = /#[0289PYLQGRJCUV]{3,}/;

describe('snapshots de fixture', () => {
  for (const path of FIXTURES) {
    it(`${path} : schéma, référentiel, aucun tag`, async () => {
      const s = readSnapshot(path);
      const ids = new Set(s.cards.map((c) => c.id));
      for (const seg of s.segment_order) {
        for (const w of s.window_order) {
          const win = s.segments[seg]!.windows[w]!;
          for (const r of win.rows) {
            expect(ids.has(r.card_id)).toBe(true);
            expect(r.wins + r.losses + r.draws + r.mirror_appearances).toBe(r.appearances); // M33
            expect(r).toHaveProperty('wr_rel'); // colonne D56 prévue, vide pour l'instant
            expect(r.wr_rel).toBeNull();
          }
          expect(win).toHaveProperty('ref_wr');
        }
      }
      const { readFileSync } = await import('node:fs');
      expect(TAG.test(readFileSync(path, 'utf-8'))).toBe(false);
    });
  }
  it('mode J0 : aucun signal', () => {
    expect(readSnapshot(FIXTURES[0]!).signals).toEqual([]);
  });
  it('rejette une forme inconnue', () => {
    expect(() => validateSnapshot({ schema_version: 99 })).toThrow(/schema_version/);
    expect(() => validateSnapshot(null)).toThrow();
  });
});

describe('choix du snapshot du build', () => {
  it('SITE_SNAPSHOT, puis dernier data/snapshots, puis fixture', () => {
    const root = mkdtempSync(join(tmpdir(), 'site-'));
    const site = join(root, 'site');
    mkdirSync(site);
    expect(locateSnapshot(site, undefined)).toEqual({ path: resolve(site, FIXTURE_SNAPSHOT), origin: 'fixture' });
    const dir = join(root, 'data', 'snapshots');
    mkdirSync(dir, { recursive: true });
    for (const name of ['2026-11-19.json', '2026-11-20.json', 'notes.json']) writeFileSync(join(dir, name), '{}');
    expect(locateSnapshot(site, undefined)).toEqual({ path: join(dir, '2026-11-20.json'), origin: 'data' });
    expect(locateSnapshot(site, 'x.json')).toEqual({ path: resolve(site, 'x.json'), origin: 'env' });
  });
});
