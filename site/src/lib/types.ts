/**
 * Données lues par le site au build : snapshot `card_snapshot/1|2` (`data/snapshots/AAAA-MM-JJ.json`)
 * et séries `card_series/1|2` (`data/site/series-<saison>.json`) ; `/2` (D108) : comptes pondérés
 * (nombres décimaux), Σw², `sides_raw`, méthode et `signal_readiness` (M46). Schéma de référence :
 * `docs/snapshot.schema.json` (ARCHITECTURE §11.7). Toutes les valeurs sont produites par
 * `tracker.analyze` : le site ne calcule aucune métrique (P2), il trie, filtre et met en forme.
 * Taux, intervalles, écarts et deltas sont des fractions (0,02 = 2 points) ; un champ vide vaut null.
 */

export type SegmentKey = string; // "100" | "500" | "1000" (clés de `segments`)
export type WindowKey = string; // "1" | "3" | "7" | "14" | "season"
export type Interval = [number, number];

/** M38 : décisions d'affichage tranchées par `analyze` (aucun seuil dans le site). */
export type WinrateDisplay = 'shown' | 'low_confidence' | 'hidden';
export interface CardDisplay {
  usage: 'shown' | 'insufficient';
  winrate: WinrateDisplay; // règle commune au winrate brut et à `wr_rel`
  winrate_in: WinrateDisplay;
}

export interface CardCounts {
  appearances: number;
  mirror_appearances: number;
  wins: number;
  losses: number;
  draws: number;
  wins_opp_out: number;
  losses_opp_out: number;
  evo_appearances: number;
  hero_appearances: number;
  variant_known: number;
}

/** Métriques d'une carte sur une fenêtre ou un jour (M33, M37, M38, M44). */
export interface CardMetrics extends CardCounts {
  card_id: number;
  decks: number;
  usage: number | null;
  usage_ci: Interval | null;
  games_wr: number;
  winrate: number | null;
  winrate_ci: Interval | null;
  g_in: number;
  g_out: number;
  /** `/2` (D108) : Σw² de `games_wr` et de `g_out` (absents des fichiers `/1`). */
  games_wr_w2?: number;
  g_out_w2?: number;
  winrate_in: number | null;
  winrate_in_ci: Interval | null;
  ref_c: number | null;
  ref_stratified: boolean;
  wr_rel: number | null;
  wr_rel_ci: Interval | null;
  mirror_rate: number | null;
  evo_share: number | null;
  hero_share: number | null;
  display: CardDisplay;
}

/** Ligne de `cards[]` d'une fenêtre du snapshot : métriques et deltas M36 (`null` pour `season`). */
export interface CardRow extends CardMetrics {
  delta: number | null;
  rel_delta: number | null;
  winrate_delta: number | null;
  wr_rel_delta: number | null;
}

export interface WindowMeta {
  length: number;
  start: string | null;
  end: string;
  complete: boolean;
  days_used: number;
  days_invalid: string[];
}

export interface Totals {
  decks: number;
  sides_unranked: number;
  wins: number;
  losses: number;
  draws: number;
  wins_opp_out: number;
  losses_opp_out: number;
  variant_known: number;
  unranked_share: number | null; // M33 : part des decks face à un adversaire hors segment
  /** `/1` seulement (plafond, avant D108). */
  sides_capped?: number;
  capped_share?: number | null;
  /** `/2` (D108) : côtés candidats bruts, part de poids retirée, Σw². */
  sides_raw?: number;
  weight_removed_share?: number | null;
  decks_w2?: number;
  games_w2?: number;
  games_opp_out_w2?: number;
}

/** M46 (`/2`) : calculabilité des signaux. */
export interface ReadinessGroup {
  ready: boolean;
  first_day: string | null;
  first_publication: string | null;
}
export interface SignalReadiness {
  reference_segment: number;
  valid_streak: number;
  groups: Record<string, ReadinessGroup>;
}

/** M43 : winrate moyen d'un deck du segment, global et par strate d'adversaire. */
export interface Reference {
  ref_wr: number | null;
  ref_wr_n: number;
  ref_wr_ci: Interval | null;
  ref_wr_in: number | null;
  ref_wr_in_n: number;
  ref_wr_in_ci: Interval | null;
  ref_wr_out: number | null;
  ref_wr_out_n: number;
  ref_wr_out_ci: Interval | null;
  stratified: boolean;
  display: WinrateDisplay;
}

export interface WindowStats {
  window: WindowMeta;
  totals: Totals;
  reference: Reference;
  cards: CardRow[];
}

export interface SegmentStats {
  windows: Record<WindowKey, WindowStats>;
}

export type SignalType = 'RISING' | 'FALLING' | 'ANOMALY';

/**
 * M39 / M40. Pour ANOMALY : `window` = 1, `u0` = p0 (référence de `ANOMALY_BASELINE_DAYS` jours),
 * `z` vide pour une carte nouvelle. Contexte M44 (`wr_rel`, `winrate`…) vide sous
 * `WINRATE_MIN_GAMES`.
 */
export interface Signal {
  card_id: number;
  segment: number;
  window: number;
  type: SignalType;
  direction: 'up' | 'down';
  u0: number;
  u1: number;
  delta: number;
  rel_delta: number | null;
  z: number | null;
  a0: number;
  a1: number;
  n0: number;
  n1: number;
  top100_lead: boolean;
  games_wr: number | null;
  wr_rel: number | null;
  wr_rel_ci: Interval | null;
  ref_c: number | null;
  ref_stratified: boolean | null;
  winrate: number | null;
  winrate_ci: Interval | null;
}

export interface CardRef {
  name: string | null;
  icon: string | null; // URL de l'API, jamais copiée (§11.3)
  rarity: string | null;
  elixirCost: number | null;
}

export type Threshold = number | string | boolean | number[] | string[] | Record<string, number>;

export interface Snapshot {
  schema: 'card_snapshot/1' | 'card_snapshot/2';
  D: string; // AAAA-MM-JJ
  season_id: string;
  computed_at: string | null;
  source: 'collect' | 'j0_probe';
  certified: boolean;
  last_run_at: string | null;
  day_valid: boolean;
  reasons: string[];
  partial_day: boolean;
  config_hash: string;
  git_sha: string | null;
  /** Mode J0 : période de la sonde (bandeau permanent M42). */
  j0: J0Info | null;
  /** Clés de §10 en vigueur, recopiées par `analyze` (relues par S4 et par le site), dont `COLLECT_INTERVAL_H` (D67). */
  thresholds: Record<string, Threshold>;
  windows: WindowKey[];
  segments: Record<SegmentKey, SegmentStats>;
  signals: Signal[];
  /** `/2` seulement ; absent d'un `/1` = « tous les types calculables » (M46, compatibilité). */
  signal_readiness?: SignalReadiness;
  cards: Record<string, CardRef>;
  calibration: Record<string, unknown> | null;
}

export interface J0Info {
  first_run_at?: string;
  last_run_at?: string;
  days_exploitable?: string[];
  [key: string]: unknown;
}

export interface SeriesDay {
  day: string;
  valid: boolean;
  reasons: string[];
  partial_day: boolean;
}

export interface SeriesTotals extends Totals {
  season_id: string;
  day: string;
  segment: number;
  partial_day: boolean;
  hours: number;
  reference: Reference;
}

export interface SeriesCard extends CardMetrics {
  season_id: string;
  day: string;
  segment: number;
  usage_7: number | null;
  usage_7_ci: Interval | null;
}

export interface Series {
  schema: 'card_series/1' | 'card_series/2';
  /** `/2` : méthode de comptage des lignes (M41 v2.13) ; absente d'un `/1` = `recent_cap_v1`. */
  card_stats_method?: string;
  season_id: string;
  until: string;
  source: 'collect' | 'j0_probe';
  certified: boolean;
  computed_at: string | null;
  config_hash: string;
  days: SeriesDay[];
  totals: SeriesTotals[];
  cards: SeriesCard[];
}
