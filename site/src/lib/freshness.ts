/** M42 : bloc de fraîcheur et bandeaux. Comparaisons de dates seulement (ARCHITECTURE §11.2). */
import { dateTimeUtc, day } from './format';
import type { Snapshot } from './types';

const HOUR_MS = 3_600_000;

/** Vrai si `now − computed_at > staleAfterH` heures. Faux si la date est illisible. */
export function isStale(nowMs: number, computedAt: string | null, staleAfterH: number): boolean {
  if (!computedAt) return false;
  const computed = Date.parse(computedAt);
  if (Number.isNaN(computed)) return false;
  return nowMs - computed > staleAfterH * HOUR_MS;
}

export function sourceText(snapshot: Snapshot): string {
  if (snapshot.source === 'j0_probe') return 'sonde J0';
  const top = snapshot.thresholds.RANKING_TARGET_SIZE;
  return `collecte (Top ${String(top)})${snapshot.certified ? '' : ', non certifiée'}`;
}

export function freshnessText(snapshot: Snapshot): string {
  return [
    `Données jusqu'au ${day(snapshot.D)} 23:59 UTC`,
    `calculées le ${dateTimeUtc(snapshot.computed_at)}`,
    `dernière collecte ${dateTimeUtc(snapshot.last_run_at)}`,
    `source : ${sourceText(snapshot)}`,
  ].join(' · ');
}

/** Bandeau permanent du mode J0 (remplace le bandeau de retard). */
export function j0Banner(snapshot: Snapshot): string | null {
  if (snapshot.source !== 'j0_probe') return null;
  const from = snapshot.j0?.first_run_at ? dateTimeUtc(snapshot.j0.first_run_at) : '…';
  const to = snapshot.j0?.last_run_at ? dateTimeUtc(snapshot.j0.last_run_at) : '…';
  const days = snapshot.j0?.days_exploitable;
  const used = days?.length ? ` ; jours exploitables : ${days.map(day).join(', ')}` : '';
  return `Données de démonstration : sonde de faisabilité du ${from} au ${to}${used} ; pas de tendance calculable`;
}

/** Bandeau « Jour D incomplet » avec les raisons (M26), ou `null`. */
export function invalidDayBanner(snapshot: Snapshot): string | null {
  if (snapshot.day_valid) return null;
  const reasons = snapshot.reasons.length ? ` : ${snapshot.reasons.join(' ; ')}` : '';
  return `Jour ${day(snapshot.D)} incomplet${reasons}`;
}

export const STALE_BANNER = 'Données en retard';
