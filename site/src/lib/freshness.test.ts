import { describe, expect, it } from 'vitest';
import { freshnessText, invalidDayBanner, isStale, j0Banner, UNKNOWN_COMPUTED_AT } from './freshness';
import { readSnapshot } from './data';
import { COLLECT_SNAPSHOT, J0_SNAPSHOT } from './fixtures';

const j0 = readSnapshot(J0_SNAPSHOT);
const collect = readSnapshot(COLLECT_SNAPSHOT);
const HOUR = 3_600_000;

describe('M42', () => {
  it('bandeau de retard à 31 h et non à 29 h (seuil lu dans le snapshot)', () => {
    const limit = Number(collect.thresholds.SITE_STALE_AFTER_H);
    const t0 = Date.parse(collect.computed_at!);
    expect(isStale(t0 + 31 * HOUR, collect.computed_at, limit)).toBe(true);
    expect(isStale(t0 + 29 * HOUR, collect.computed_at, limit)).toBe(false);
    expect(isStale(t0 + limit * HOUR, collect.computed_at, limit)).toBe(false);
  });
  it('B7 : computed_at absent ou illisible → en retard, « heure de calcul inconnue »', () => {
    const limit = Number(collect.thresholds.SITE_STALE_AFTER_H);
    const now = Date.parse(collect.computed_at!);
    expect(isStale(now, null, limit)).toBe(true);
    expect(isStale(now, '', limit)).toBe(true);
    expect(isStale(now, undefined, limit)).toBe(true);
    expect(isStale(now, 'pas une date', limit)).toBe(true);
    const text = freshnessText({ ...collect, computed_at: null, last_run_at: null });
    expect(text).toContain(` · ${UNKNOWN_COMPUTED_AT} · `);
    expect(UNKNOWN_COMPUTED_AT).toBe('heure de calcul inconnue');
    expect(text).not.toContain('calculées le');
  });
  it('bloc de fraîcheur', () => {
    expect(freshnessText(collect)).toBe(
      "Données jusqu'au 20/11/2026 23:59 UTC · calculées le 21/11/2026 03:52 UTC · dernière collecte 21/11/2026 03:17 UTC · source : collecte (Top 1000)",
    );
    expect(freshnessText(j0)).toMatch(/source : sonde J0$/);
  });
  it('bandeau J0 permanent, absent en collecte', () => {
    expect(j0Banner(j0)).toBe(
      'Données de démonstration : sonde de faisabilité du 12/11/2026 00:00 UTC au 14/11/2026 13:17 UTC ; jours exploitables : 12/11/2026, 13/11/2026 ; pas de tendance calculable',
    );
    expect(j0Banner(collect)).toBeNull();
  });
  it('jour invalide', () => {
    expect(invalidDayBanner(collect)).toBeNull();
    expect(invalidDayBanner({ ...collect, day_valid: false, reasons: ['M23 : écart de 7 h'] })).toBe(
      'Jour 20/11/2026 incomplet : M23 : écart de 7 h',
    );
  });
});
