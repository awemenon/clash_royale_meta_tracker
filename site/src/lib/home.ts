/**
 * Accueil S1, variante C (GDD M47, D96) et calculabilité des signaux (M46). Le site **filtre,
 * compte et trie** les signaux publiés ; il ne calcule ni métrique ni date : les dates des premiers
 * signaux sont lues telles quelles dans `signal_readiness` (`first_publication`).
 */
import { SITE_HOME_CARDS_PER_TYPE } from '../config';
import { day, int, segmentLabel } from './format';
import { daySignals, shownSignals, SIGNAL_LABELS, SIGNAL_TYPES } from './signals';
import { cardName, nameMap, signalLinkCount } from './table';
import type { Signal, SignalType, Snapshot } from './types';
import { defaultView, segmentOrder } from './view';

/* ---------- M46 : calculabilité ---------- */

/** Groupe de `signal_readiness` des ruptures d'un jour ; les autres clés sont des fenêtres (« 3 », « 7 »). */
export const ANOMALY_GROUP = 'anomaly';
/** Ordre des parties de la phrase des dates (M47 (5)). */
export const READINESS_ORDER: readonly string[] = ['3', ANOMALY_GROUP, '7'];

/**
 * Types calculables (M46, « Type calculable ») : RISING et FALLING si un groupe de fenêtre est
 * prêt, ANOMALY si `"anomaly"` l'est. Snapshot sans `signal_readiness` (`card_snapshot/1`, ou clé
 * absente) : les trois (comportement v2.10, D98 (1)).
 */
export function calculableTypes(snapshot: Pick<Snapshot, 'signal_readiness'>): Set<SignalType> {
  const readiness = snapshot.signal_readiness;
  if (!readiness || !readiness.groups || typeof readiness.groups !== 'object') return new Set(SIGNAL_TYPES);
  const groups = Object.entries(readiness.groups);
  const out = new Set<SignalType>();
  if (groups.some(([key, g]) => key !== ANOMALY_GROUP && g?.ready === true)) {
    out.add('RISING');
    out.add('FALLING');
  }
  if (readiness.groups[ANOMALY_GROUP]?.ready === true) out.add('ANOMALY');
  return out;
}

/** Une partie de la phrase des dates : « sur 3 jours le 22/11/2026 »… (M47 (5)). */
function readinessPart(key: string, date: string): string {
  return key === ANOMALY_GROUP ? `ruptures d'un jour (ANOMALY) le ${day(date)}` : `sur ${key} jours le ${day(date)}`;
}

/**
 * M47 (5) : « Premiers signaux possibles, s'il ne manque aucun jour : {parties}. », pour chaque
 * groupe **non prêt** dont `first_publication` n'est pas `null`, dans l'ordre « 3 », « anomaly »,
 * « 7 » (puis les autres fenêtres éventuelles, croissantes) ; `null` s'il n'y a aucune partie.
 */
export function firstSignalsText(snapshot: Pick<Snapshot, 'signal_readiness'>): string | null {
  const groups = snapshot.signal_readiness?.groups;
  if (!groups || typeof groups !== 'object') return null;
  const extra = Object.keys(groups).filter((k) => !READINESS_ORDER.includes(k)).sort((a, b) => Number(a) - Number(b));
  const parts = [...READINESS_ORDER, ...extra].flatMap((key) => {
    const g = groups[key];
    return g && g.ready !== true && typeof g.first_publication === 'string' ? [readinessPart(key, g.first_publication)] : [];
  });
  return parts.length ? `Premiers signaux possibles, s'il ne manque aucun jour : ${parts.join(' ; ')}.` : null;
}

/* ---------- M47 (1) : lignes (carte, type) ---------- */

export interface HomeLine {
  card_id: number;
  name: string;
  type: SignalType;
  /** Signaux affichés de ce type pour cette carte, au plus un par segment, Top 1000 → Top 100. */
  signals: Signal[];
  top100Lead: boolean;
  contradictory: boolean;
}

/** Plus grand `|z|` des signaux de la ligne ; un `z` vide compte comme le plus petit. */
function strongest(line: HomeLine): number {
  return Math.max(...line.signals.map((s) => (s.z === null ? Number.NEGATIVE_INFINITY : Math.abs(s.z))));
}

const collator = new Intl.Collator('fr');

/** Ordre dans un type : « Top 100 d'abord » (R5), `|z|` décroissant, nom (`fr`), `card_id`. */
export function compareLines(a: HomeLine, b: HomeLine): number {
  if (a.top100Lead !== b.top100Lead) return a.top100Lead ? -1 : 1;
  const za = strongest(a);
  const zb = strongest(b);
  if (za !== zb) return zb > za ? 1 : -1;
  return collator.compare(a.name, b.name) || a.card_id - b.card_id;
}

/**
 * Lignes de l'accueil, dans l'ordre RISING, FALLING, ANOMALY puis l'ordre de `compareLines`. La
 * règle d'affichage de M39 est appliquée d'abord à chaque couple (carte, segment) (D94 (2)) : un
 * 3 j masqué par un 7 j de même type n'est ni montré ni compté. Seuls les types calculables
 * (M46) ont des lignes ; un jour invalide n'en a aucune (`daySignals`).
 */
export function homeLines(snapshot: Snapshot): HomeLine[] {
  const signals = daySignals(snapshot);
  const calculable = calculableTypes(snapshot);
  const names = nameMap(snapshot);
  const segments = [...segmentOrder(snapshot)].reverse(); // Top 1000, Top 500, Top 100
  const byKey = new Map<string, HomeLine>();
  const cards = [...new Set(signals.map((s) => s.card_id))];
  for (const segment of segments) {
    for (const card of cards) {
      const shown = shownSignals(signals, card, segment);
      for (const s of shown.signals) {
        if (!calculable.has(s.type)) continue;
        const key = `${s.type}:${card}`;
        let line = byKey.get(key);
        if (!line) {
          line = { card_id: card, name: cardName(names, card), type: s.type, signals: [], top100Lead: false, contradictory: false };
          byKey.set(key, line);
        }
        if (line.signals.some((x) => String(x.segment) === segment)) continue; // au plus un par segment
        line.signals.push(s);
        if (s.top100_lead) line.top100Lead = true;
        if (shown.contradictory && s.type !== 'ANOMALY') line.contradictory = true;
      }
    }
  }
  const lines = [...byKey.values()];
  return SIGNAL_TYPES.flatMap((type) => lines.filter((l) => l.type === type).sort(compareLines));
}

/** Limite par type : `thresholds.SITE_HOME_CARDS_PER_TYPE` si publiée, sinon `site/src/config.ts`. */
export function homeCardsPerType(snapshot: Pick<Snapshot, 'thresholds'>): number {
  const value = snapshot.thresholds.SITE_HOME_CARDS_PER_TYPE;
  return typeof value === 'number' && Number.isInteger(value) && value > 0 ? value : SITE_HOME_CARDS_PER_TYPE;
}

/* ---------- M47 (3)–(4) : phrase-titre et contexte ---------- */

/** Une partie de la phrase-titre : symbole (lu `aria-hidden`) et texte sans le symbole. */
export interface HeadlinePart {
  type: SignalType;
  symbol: string;
  text: string;
}

export type Headline =
  | { kind: 'invalid'; text: string }
  | { kind: 'not_ready'; text: string; streak: string }
  | { kind: 'signals'; parts: HeadlinePart[]; joins: string[]; end: string }
  | { kind: 'none'; text: string };

export const NO_SIGNAL_TEXT = 'Aucun signal au-dessus des seuils aujourd\'hui.';
export const NOT_READY_TEXT = 'Pas encore assez de jours pour calculer des signaux.';

const PART_TEXTS: Record<SignalType, [string, (k: string) => string]> = {
  RISING: ['1 carte monte', (k) => `${k} cartes montent`],
  FALLING: ['1 carte chute', (k) => `${k} cartes chutent`],
  ANOMALY: ['1 carte a une rupture d\'un jour', (k) => `${k} cartes ont une rupture d'un jour`],
};

/** Jointure de M47 (3) : « {P1}. », « {P1} et {P2}. », « {P1}, {P2} et {P3}. ». */
function joinsFor(n: number): string[] {
  return Array.from({ length: Math.max(0, n - 1) }, (_, i) => (i === n - 2 ? ' et ' : ', '));
}

export interface HomeModel {
  headline: Headline;
  /** Phrases de contexte (M47 (4)), dans l'ordre ; « Méthode » est un lien dans la page. */
  context: string[];
  /** Phrase des dates des premiers signaux (M47 (5)), ou `null`. */
  firstSignals: string | null;
  /** Lignes affichées par type (au plus la limite), avec la ligne « Et {k} autres » éventuelle. */
  groups: { type: SignalType; lines: HomeLine[]; more: MoreLine | null }[];
  /** Comptes de la phrase-titre et du contexte (toutes les lignes, pas seulement les affichées). */
  counts: Record<SignalType, number> & { lead: number; contradictory: number };
}

export interface MoreLine {
  text: string;
  links: { href: string; label: string }[];
}

export const CONTEXT_WITH_LINES = 'Tous segments, au-dessus des seuils (voir Méthode). Ouvrez une ligne pour ses chiffres.';
export const CONTEXT_WITHOUT_LINES = 'Un signal n\'est publié qu\'au-dessus des seuils de volume et d\'écart (voir Méthode).';

/** « Et {k} autres {TYPE} : » / « Et 1 autre {TYPE} : » et ses liens vers S2 filtrée (M47 (1)). */
function moreLine(snapshot: Snapshot, type: SignalType, k: number): MoreLine | null {
  if (k <= 0) return null;
  const text = k === 1 ? `Et 1 autre ${type} :` : `Et ${int(k)} autres ${type} :`;
  const links = segmentOrder(snapshot).flatMap((segment) => {
    const n = signalLinkCount(snapshot, segment, type);
    return n > 0 ? [{ href: `/cartes?segment=${segment}&signal=${type}`, label: `${segmentLabel(segment)} (${int(n)})` }] : [];
  });
  return { text, links };
}

/** Modèle complet de la section « Signaux du jour » de S1 (M47 (1)–(5)). */
export function homeModel(snapshot: Snapshot): HomeModel {
  const lines = homeLines(snapshot);
  const calculable = calculableTypes(snapshot);
  const limit = homeCardsPerType(snapshot);
  const count = (type: SignalType) => lines.filter((l) => l.type === type).length;
  const counts = {
    RISING: count('RISING'),
    FALLING: count('FALLING'),
    ANOMALY: count('ANOMALY'),
    lead: lines.filter((l) => l.top100Lead).length,
    contradictory: lines.filter((l) => l.contradictory).length,
  };
  let headline: Headline;
  if (!snapshot.day_valid) {
    headline = { kind: 'invalid', text: `Pas de signal aujourd'hui : le jour ${day(snapshot.D)} est incomplet.` };
  } else if (calculable.size === 0) {
    const k = snapshot.signal_readiness?.valid_streak ?? 0;
    headline = { kind: 'not_ready', text: NOT_READY_TEXT, streak: `Jours valides consécutifs dans la saison : ${int(k)}.` };
  } else {
    const parts = SIGNAL_TYPES.filter((t) => calculable.has(t) && counts[t] >= 1).map((type) => {
      const k = counts[type];
      const [one, many] = PART_TEXTS[type];
      return { type, symbol: SIGNAL_LABELS[type].symbol, text: k === 1 ? one : many(int(k)) };
    });
    headline = parts.length ? { kind: 'signals', parts, joins: joinsFor(parts.length), end: '.' } : { kind: 'none', text: NO_SIGNAL_TEXT };
  }
  const shown = headline.kind === 'signals' || headline.kind === 'none' ? lines : [];
  const context: string[] = [];
  if (shown.length > 0) {
    if (counts.lead === 1) context.push('Dont 1 repérée d\'abord dans le Top 100.');
    else if (counts.lead > 1) context.push(`Dont ${int(counts.lead)} repérées d'abord dans le Top 100.`);
    if (counts.contradictory > 0) context.push(`Dont ${int(counts.contradictory)} avec des signaux contradictoires.`);
    context.push(CONTEXT_WITH_LINES);
  } else {
    context.push(CONTEXT_WITHOUT_LINES);
  }
  const groups = SIGNAL_TYPES.flatMap((type) => {
    const ofType = shown.filter((l) => l.type === type);
    if (!ofType.length) return [];
    return [{ type, lines: ofType.slice(0, limit), more: moreLine(snapshot, type, ofType.length - limit) }];
  });
  return { headline, context, firstSignals: firstSignalsText(snapshot), groups, counts };
}

/** Texte de la phrase-titre tel qu'un lecteur d'écran le lit (sans symboles) ou affiché (avec). */
export function headlineText(headline: Headline, withSymbols = false): string {
  if (headline.kind !== 'signals') return headline.text;
  const parts = headline.parts.map((p, i) => `${withSymbols ? `${p.symbol} ` : ''}${p.text}${headline.joins[i] ?? ''}`);
  return `${parts.join('')}${headline.end}`;
}

/** Libellé « {TYPE} · {Top S}, {Top S} » de la ligne repliée (M47 (6)). */
export function lineWhat(line: HomeLine): string {
  return `${line.type} · ${line.signals.map((s) => segmentLabel(String(s.segment))).join(', ')}`;
}

/** Liens « Cartes les plus jouées » (M47 (8)) : le segment par défaut n'est pas écrit dans l'URL. */
export function mostPlayedLinks(snapshot: Snapshot): { href: string; label: string }[] {
  const fallback = defaultView(snapshot).segment;
  return segmentOrder(snapshot).map((segment) => ({
    href: segment === fallback ? '/cartes' : `/cartes?segment=${segment}`,
    label: segmentLabel(segment),
  }));
}
