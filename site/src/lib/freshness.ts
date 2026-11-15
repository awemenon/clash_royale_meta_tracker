/** M42 : bloc de fraîcheur et bandeaux. Comparaisons de dates seulement (ARCHITECTURE §11.2). */
import { dateTimeUtc, day } from './format';
import type { Snapshot } from './types';

const HOUR_MS = 3_600_000;

/**
 * Vrai si `now − computed_at > staleAfterH` heures. Une heure de calcul absente (`null`, permis par
 * le schéma) ou illisible est traitée comme en retard (B7) : des données sans date ne doivent pas
 * paraître fraîches.
 */
export function isStale(nowMs: number, computedAt: string | null | undefined, staleAfterH: number): boolean {
  if (!computedAt) return true;
  const computed = Date.parse(computedAt);
  if (Number.isNaN(computed)) return true;
  return nowMs - computed > staleAfterH * HOUR_MS;
}

/** B7 : texte du bloc de fraîcheur quand `computed_at` manque. */
export const UNKNOWN_COMPUTED_AT = 'heure de calcul inconnue';

export function sourceText(snapshot: Snapshot): string {
  if (snapshot.source === 'j0_probe') return 'sonde J0';
  const top = snapshot.thresholds.RANKING_TARGET_SIZE;
  return `collecte (Top ${String(top)})${snapshot.certified ? '' : ', non certifiée'}`;
}

export function freshnessText(snapshot: Snapshot): string {
  return [
    `Données jusqu'au ${day(snapshot.D)} 23:59 UTC`,
    snapshot.computed_at ? `calculées le ${dateTimeUtc(snapshot.computed_at)}` : UNKNOWN_COMPUTED_AT,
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
