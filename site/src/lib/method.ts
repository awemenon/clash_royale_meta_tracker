/** S4 (GDD §10.8) : textes de la page Méthode qui dépendent du snapshot ou de la spec (M44). */
import { EMPTY, int, pct, points, segmentLabel, windowLabel } from './format';
import { collectIntervalH, hoursText } from './freshness';
import type { Snapshot } from './types';
import { segmentOrder } from './view';

/** Limite « rang approché » (S4, texte exact D67) : valeur lue dans `thresholds`, jamais écrite en dur. */
export function rankLimitText(snapshot: Snapshot): string {
  const interval = collectIntervalH(snapshot);
  return interval === null
    ? "Le rang d'un joueur n'est connu qu'à l'intervalle de collecte près"
    : `Le rang d'un joueur n'est connu qu'à ${hoursText(interval)} près (intervalle de collecte)`;
}

/** Suite de la limite du rang (explication, hors texte exact). */
export const RANK_LIMIT_DETAIL = 'Un joueur qui entre ou sort du segment entre deux relevés peut être mal classé.';

/** S4 (4) : les trois premières limites de M44, chacune écrite (spec v2.7). */
export const REFERENCE_LIMITS = [
  "l'incertitude de la référence est négligée (elle porte sur tous les decks du segment, donc sur bien plus de parties que la carte) ;",
  'une carte très jouée pèse dans sa propre référence, ce qui rapproche son écart de 0 ;',
  'la strate hors segment mélange des adversaires de forces différentes (joueurs sans rang et joueurs classés au-delà du segment).',
] as const;

/** S4 (5) : quatrième limite de M44 (v2.7, D67). */
export const LEVEL_ARCHETYPE_LIMIT =
  "L'écart ne tient pas compte du niveau des cartes ni des archétypes : les niveaux n'entrent dans aucune statistique et la référence est un deck moyen du segment, quel que soit le deck où la carte est jouée.";

/*
 * Textes de S4 liés à la pondération (GDD §10.8, v2.13 D108 (7), T5 et T9 v2.14 D111). Ils sont
 * écrits comme dans la spec : `**libellé**` en gras, `` `CLÉ` `` en code (rendu par `RichText`),
 * `{CLÉ}` remplacé par la valeur lue dans `thresholds` (« — » si elle manque), jamais en dur.
 */

/** Valeur d'un seuil telle que publiée (objet ou liste en JSON), « — » si elle manque. */
export function thresholdValue(snapshot: Snapshot, key: string): string {
  const t = snapshot.thresholds;
  if (!(key in t)) return EMPTY;
  const value = t[key];
  return typeof value === 'object' && value !== null ? JSON.stringify(value) : String(value);
}

const asPct = (s: Snapshot, key: string) => (typeof s.thresholds[key] === 'number' ? pct(s.thresholds[key] as number) : EMPTY);
const asPts = (s: Snapshot, key: string) => (typeof s.thresholds[key] === 'number' ? points(s.thresholds[key] as number) : EMPTY);

/** T1 : deck compté. */
export function deckCountedText(s: Snapshot): string {
  const v = (k: string) => thresholdValue(s, k);
  return `**Deck compté** : le deck d'un joueur classé dans le segment, en Path of Legends (\`CARD_STATS_BATTLE_TYPES\` = ${v('CARD_STATS_BATTLE_TYPES')}), compté avec le poids de sa partie (voir Pondération). Son adversaire peut être hors classement : il reste l'adversaire, mais son deck n'est pas compté. Les nombres de decks, d'apparitions et de parties du site sont des sommes de poids, affichées sans décimale (partie entière).`;
}

/** T2 : pondération (D108). */
export function weightingText(s: Snapshot): string {
  const cap = thresholdValue(s, 'PER_PLAYER_DAILY_CAP');
  return `**Pondération** : toutes les parties d'un joueur classé comptent, quelle que soit leur heure. S'il a joué au plus ${cap} parties dans la journée (jour UTC), chacune compte pour 1 ; s'il en a joué n, plus de ${cap}, chacune compte pour ${cap} / n. Un joueur ne pèse donc jamais plus de ${cap} parties par jour (\`PER_PLAYER_DAILY_CAP\`, actif : ${thresholdValue(s, 'PER_PLAYER_DAILY_CAP_ENABLED')}).`;
}

/**
 * T2b : volumes de la fenêtre `SITE_DEFAULT_WINDOW` du plus grand segment, lus dans ses totaux
 * (`sides_raw` entier, `decks` tronqué, `weight_removed_share` en %) ; `null` (phrase omise) si
 * `sides_raw` manque (snapshot `/1`) ou vaut 0.
 */
export function weightingVolumeText(s: Snapshot): string | null {
  const segment = segmentOrder(s).at(-1);
  const window = String(s.thresholds.SITE_DEFAULT_WINDOW);
  const totals = segment === undefined ? undefined : s.segments[segment]?.windows[window]?.totals;
  if (!totals || typeof totals.sides_raw !== 'number' || totals.sides_raw === 0) return null;
  return `Fenêtre de ${windowLabel(window)}, ${segmentLabel(segment!)} : ${int(totals.sides_raw)} decks joués, qui comptent pour ${int(totals.decks)} après pondération (${pct(totals.weight_removed_share)} du poids retiré).`;
}

/** T3 : usage. */
export function usageText(s: Snapshot): string {
  return `**Usage** : part des decks comptés qui contiennent la carte, chaque deck avec son poids. Affiché à partir de ${thresholdValue(s, 'USAGE_MIN_DECKS')} decks pondérés (\`USAGE_MIN_DECKS\`), sinon « volume insuffisant ».`;
}

/** T4 : winrate. */
export function winrateText(s: Snapshot): string {
  const v = (k: string) => thresholdValue(s, k);
  return `**Winrate** : victoires pondérées sur parties pondérées. Masqué sous ${v('WINRATE_MIN_GAMES')} parties pondérées (\`WINRATE_MIN_GAMES\`), marqué « faible confiance » sous ${v('WINRATE_CONFIDENT_GAMES')} (\`WINRATE_CONFIDENT_GAMES\`).`;
}

/** T5 (v2.14, D111) : intervalles de Wilson sur la somme des poids. */
export function intervalsText(s: Snapshot): string {
  return `**Intervalles** : intervalle de Wilson à z = ${thresholdValue(s, 'CI_Z')} (\`CI_Z\`), calculé sur le nombre pondéré de decks ou de parties (somme des poids), le même que celui des seuils ; affiché « [a – b] ».`;
}

/** T6 : RISING / FALLING. */
export function risingFallingText(s: Snapshot): string {
  const v = (k: string) => thresholdValue(s, k);
  return `**RISING** (monte) et **FALLING** (chute) : usage d'une fenêtre de ${v('SIGNAL_WINDOWS_DAYS')} jours (\`SIGNAL_WINDOWS_DAYS\`) comparé à la fenêtre précédente. Il faut au moins ${v('SIGNAL_MIN_DECKS')} decks pondérés dans chaque fenêtre, ${v('SIGNAL_MIN_APPEARANCES')} apparitions pondérées en tout, |z| ≥ ${v('SIGNAL_Z_MIN')}, un écart d'au moins ${asPts(s, 'SIGNAL_MIN_ABS_DELTA')} et une variation relative d'au moins ${asPct(s, 'SIGNAL_MIN_REL_DELTA')}.`;
}

/** T7 : ANOMALY. */
export function anomalyText(s: Snapshot): string {
  const v = (k: string) => thresholdValue(s, k);
  return `**ANOMALY** (rupture d'un jour) : usage du jour comparé aux ${v('ANOMALY_BASELINE_DAYS')} jours précédents, avec au moins ${v('ANOMALY_MIN_DECKS')} decks pondérés le jour même, |z| ≥ ${v('ANOMALY_Z_MIN')}, un écart d'au moins ${asPts(s, 'ANOMALY_MIN_ABS_DELTA')} et une variation relative d'au moins ${asPct(s, 'ANOMALY_MIN_REL_DELTA')} ; une carte nouvelle demande ${v('ANOMALY_NEW_CARD_MIN_APPEARANCES')} apparitions pondérées. Jamais un jour de reset.`;
}

/** T8 (Pourquoi un écart à la référence) : seuil des strates. */
export function stratumText(s: Snapshot): string {
  return `Chaque strate doit compter au moins ${thresholdValue(s, 'REF_STRATUM_MIN_GAMES')} parties pondérées (\`REF_STRATUM_MIN_GAMES\`), sinon la référence globale du segment sert de repli (« référence globale »).`;
}

/** T9 (v2.14, D111) : sixième limite connue, parties d'un même joueur non indépendantes. */
export function dependenceLimitText(s: Snapshot): string {
  return `Les parties d'un même joueur ne sont pas indépendantes (même deck, mêmes niveaux). Les intervalles en tiennent compte en partie, puisqu'un joueur n'y pèse jamais plus de ${thresholdValue(s, 'PER_PLAYER_DAILY_CAP')} parties par jour, mais ils peuvent rester trop étroits.`;
}

export type RichPart = { kind: 'text' | 'strong' | 'code'; text: string };

/** Découpe un texte de la spec en morceaux : `**gras**`, `` `code` `` et texte simple. */
export function richParts(text: string): RichPart[] {
  const parts: RichPart[] = [];
  const re = /\*\*(.+?)\*\*|`([^`]+)`/g;
  let last = 0;
  for (const m of text.matchAll(re)) {
    if (m.index! > last) parts.push({ kind: 'text', text: text.slice(last, m.index) });
    parts.push(m[1] !== undefined ? { kind: 'strong', text: m[1] } : { kind: 'code', text: m[2]! });
    last = m.index! + m[0].length;
  }
  if (last < text.length) parts.push({ kind: 'text', text: text.slice(last) });
  return parts;
}
