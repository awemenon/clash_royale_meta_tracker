// L72 / D86 (1) : la fixture porte les vrais liens d'icônes de l'API (card-icons.json), sauf une carte
// laissée à `icon = null` pour le repli d'icône (D86 (2)).
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { readSnapshot, snapshotFiles } from '../../src/lib/data';
import { COLLECT_DIR, J0_DIR } from '../../src/lib/fixtures';

const TAG = /#[0289PYLQGRJCUV]{3,}/;
const API_ICON = /^https:\/\/api-assets\.clashroyale\.com\/cards\/300\/[A-Za-z0-9_-]{43}\.png$/;
const VARIANT = /^https:\/\/api-assets\.clashroyale\.com\/card(evolutions|heroes)\/300\/[A-Za-z0-9_-]{43}\.png$/;
const ICONS: Record<string, { name: string; medium: string; evolutionMedium?: string; heroMedium?: string }> =
  JSON.parse(readFileSync('test/fixtures/card-icons.json', 'utf8')).cards;
const ALL = [...snapshotFiles(COLLECT_DIR), ...snapshotFiles(J0_DIR)];

describe('card-icons.json (liens réels de l’API)', () => {
  it('chaque entrée a un lien medium au format de l’API, variantes comprises, sans motif de tag', () => {
    expect(Object.keys(ICONS).length).toBeGreaterThanOrEqual(24);
    for (const c of Object.values(ICONS)) {
      expect(c.medium).toMatch(API_ICON);
      for (const v of [c.evolutionMedium, c.heroMedium]) if (v !== undefined) expect(v).toMatch(VARIANT);
      expect(JSON.stringify(c)).not.toMatch(TAG);
      expect(c.medium).not.toContain('fixture');
    }
  });
});

describe('icônes des snapshots de la fixture', () => {
  for (const path of ALL) {
    it(`${path} : icône réelle de card-icons.json, au moins une icône nulle`, () => {
      const cards = Object.entries(readSnapshot(path).cards);
      const nulls = cards.filter(([, c]) => c.icon === null);
      expect(nulls.length).toBeGreaterThanOrEqual(1);
      for (const [id, c] of cards) {
        if (c.icon === null) continue;
        expect(c.icon).toBe(ICONS[id]?.medium);
        expect(ICONS[id]?.name).toBe(c.name);
      }
    });
  }
});
