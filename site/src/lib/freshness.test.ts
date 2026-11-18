import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import {
  collectIntervalH,
  freshnessText,
  hoursText,
  invalidDayBanner,
  isStale,
  J0_SOURCE,
  j0Banner,
  sourceText,
  UNKNOWN_COMPUTED_AT,
  UNKNOWN_LAST_RUN,
} from './freshness';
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
  it('bloc de fraîcheur : cadence lue dans le snapshot (D59 (3), D62 : 2 h)', () => {
    expect(collect.thresholds.COLLECT_INTERVAL_H).toBe(2);
    expect(freshnessText(collect)).toBe(
      "Données jusqu'au 20/11/2026 23:59 UTC · calculées le 21/11/2026 03:52 UTC · dernière collecte 21/11/2026 03:17 UTC · source : collecte (Top 1000, toutes les 2 h)",
    );
  });
  it('E1 : aucune cadence en dur, la valeur suit le snapshot', () => {
    const other = { ...collect, thresholds: { ...collect.thresholds, COLLECT_INTERVAL_H: 1.5 } };
    expect(sourceText(other)).toBe('collecte (Top 1000, toutes les 1,5 h)');
    const without = { ...collect.thresholds };
    delete without.COLLECT_INTERVAL_H;
    expect(collectIntervalH({ ...collect, thresholds: without })).toBeNull();
    expect(sourceText({ ...collect, thresholds: without })).toBe('collecte (Top 1000)');
    expect(sourceText({ ...collect, certified: false })).toBe('collecte (Top 1000, toutes les 2 h), non certifiée');
    expect(hoursText(2)).toBe('2 h');
  });
  it('E3 : en mode J0, source « sonde J0, non certifiée » (M41, M42 v2.7)', () => {
    expect(freshnessText(j0)).toMatch(/ · source : sonde J0, non certifiée$/);
    expect(freshnessText(j0)).not.toContain('toutes les');
  });
  it('E2 : bandeau J0 au texte de M42 (dates et jours lus dans le snapshot, aucune durée)', () => {
    expect(j0Banner(j0)).toBe(
      'Données de démonstration : sonde de faisabilité du 13/11/2026 15:27 UTC au 15/11/2026 07:17 UTC ; jours exploitables, non certifiés : 14/11/2026 ; pas de tendance calculable',
    );
    expect(j0Banner({ ...j0, j0: { ...j0.j0, days_exploitable: [] } })).toContain('jours exploitables, non certifiés : aucun ;');
    expect(j0Banner(j0)).not.toMatch(/\d+ h\b/);
    expect(j0Banner(collect)).toBeNull();
  });
  it('M42 v2.7 : dernière collecte inconnue', () => {
    expect(freshnessText({ ...collect, last_run_at: null })).toContain(` · ${UNKNOWN_LAST_RUN} · `);
    expect(UNKNOWN_LAST_RUN).toBe('dernière collecte inconnue');
    expect(freshnessText({ ...collect, computed_at: 'pas une date' })).toContain(` · ${UNKNOWN_COMPUTED_AT} · `);
  });
  it('jour invalide', () => {
    expect(invalidDayBanner(collect)).toBeNull();
    expect(invalidDayBanner({ ...collect, day_valid: false, reasons: ['M23 : écart de 7 h'] })).toBe(
      'Jour 20/11/2026 incomplet : M23 : écart de 7 h',
    );
  });
});

describe('M42 : textes comparés à la spec v2.7 (docs/GDD.md)', () => {
  const gdd = readFileSync('../docs/GDD.md', 'utf-8');
  const m42 = gdd.split('\n').find((line) => line.startsWith('| M42 |'))!;
  const quotes = [...m42.matchAll(/« (.+?) »/g)].map((m) => m[1]!);
  it('source collecte, J0 et valeurs absentes', () => {
    expect(quotes).toContain('collecte (Top 1000, toutes les 2 h)');
    expect(sourceText(collect)).toBe('collecte (Top 1000, toutes les 2 h)');
    expect(quotes).toContain(J0_SOURCE);
    expect(quotes).toContain(UNKNOWN_COMPUTED_AT);
    expect(quotes).toContain(UNKNOWN_LAST_RUN);
    expect(quotes).toContain('Données en retard');
  });
  it('bandeau J0, modèle et cas « aucun »', () => {
    // Le modèle contient des guillemets imbriqués (« , ») : on le découpe sur ses bornes.
    const start = m42.indexOf('« Données de démonstration') + 2;
    const model = m42.slice(start, m42.indexOf('pas de tendance calculable »', start) + 'pas de tendance calculable'.length);
    expect(model).toBe(
      'Données de démonstration : sonde de faisabilité du {premier passage} au {dernier passage} ; jours exploitables, non certifiés : {liste des jours, séparés par « , »} ; pas de tendance calculable',
    );
    const regex = new RegExp(
      `^${model.replace(/\{liste[^}]+\}/, '{x}').replace(/[.*+?^$()|[\]\\]/g, '\\$&').replace(/\{[^}]+\}/g, '.+')}$`,
    );
    expect(j0Banner(j0)).toMatch(regex);
    expect(quotes).toContain('jours exploitables, non certifiés : aucun');
    expect(j0Banner({ ...j0, j0: { ...j0.j0, days_exploitable: [] } })).toContain('jours exploitables, non certifiés : aucun');
  });
  // Spec v2.11 (D96, M47) : le statut de la fenêtre quitte S1 et passe sur S2 (tuiles d'en-tête),
  // au texte commun du §10.8. Le site affiche encore « Fenêtre : {statut} » sur S1 jusqu'au lot L79 :
  // ce test ne contrôle que la spec ; le contrôle de l'absence sur S1 viendra avec L79.
  it('statut de la fenêtre (v2.11) : règle commune M35, sur S2 et non plus sur S1', () => {
    const lines = gdd.split('\n');
    const rule = lines.find((line) => line.startsWith('- **Statut d\'une fenêtre (M35)**'))!;
    expect(rule).toContain('« complète ({n} jours) » ou « incomplète ({n} jours disponibles) »');
    expect(rule).toContain('« 1 jour », « 1 jour disponible »');
    expect(rule).toContain('« , {k} jours invalides exclus ({dates}) »');
    const s2 = lines.find((line) => line.startsWith('| S2 |'))!;
    expect(s2).toContain('le statut de la fenêtre (`complete`, `days_used`)');
    const s1 = lines.find((line) => line.startsWith('| S1 |'))!;
    expect(s1).toMatch(/\*\*Quittent S1\*\*[^.]*le statut de la fenêtre/);
    expect(s1).not.toContain('« Fenêtre : {statut} »');
    const criterion = lines.find((line) => line.startsWith('- [ ] **Statut de fenêtre (§10.8, E6 ; v2.11 : sur S2)**'))!;
    expect(criterion).toContain('« incomplète (… jours disponibles) »');
    expect(criterion).toContain('« complète (7 jours) »');
  });
});
