/**
 * Forme du snapshot quotidien `data/snapshots/AAAA-MM-JJ.json` lue par le site.
 *
 * Provisoire : contenu minimal de M41 (GDD §10.6) et ARCHITECTURE §11.1, en attendant
 * `docs/snapshot.schema.json` (T31). Toutes les valeurs sont produites par `tracker.analyze` :
 * le site ne calcule aucune métrique (P2), il trie, filtre et met en forme.
 * Les taux sont des fractions dans [0, 1] ; les deltas d'usage sont des fractions (0.02 = 2 points).
 */

export type SegmentKey = string; // "100" | "500" | "1000"
export type WindowKey = string; // "1" | "3" | "7" | "14" | "season"
export type Interval = [number, number];

/** M38 : règle d'affichage déjà tranchée par `analyze` (aucun seuil dans le site). */
export interface RowDisplay {
  usage: 'ok' | 'insufficient';
  winrate: 'ok' | 'low_confidence' | 'hidden';
}

export interface CardRow {
  card_id: number;
  appearances: number;
  mirror_appearances: number;
  wins: number;
  losses: number;
  draws: number;
  games_wr: number;
  evo_appearances: number;
  hero_appearances: number;
  usage: number | null;
  usage_ci: Interval | null;
  winrate: number | null;
  winrate_ci: Interval | null;
  mirror_rate: number | null;
  evo_share: number | null;
  hero_share: number | null;
  delta: number | null;
  rel_delta: number | null;
  winrate_delta: number | null;
  /**
   * M44 (D56, spec v2.5) : écart du winrate à la référence de la carte, en fraction
   * (0.012 = +1,2 pt), avec son intervalle (Wilson du winrate brut − `ref_c`). Affiché en
   * premier, sous la règle `display.winrate`. `null` tant que `analyze` ne le produit pas.
   */
  wr_rel: number | null;
  wr_rel_ci: Interval | null;
  ref_c: number | null;
  ref_stratified: boolean | null;
  display: RowDisplay;
}

export interface WindowStats {
  decks: number;
  complete: boolean;
  days_used: number;
  /** M43 : winrate moyen d'un deck du segment sur la fenêtre (`null` si non calculé). */
  ref_wr: number | null;
  ref_wr_ci: Interval | null;
  ref_games: number | null;
  ref_display: 'ok' | 'hidden';
  /** M33 : part des decks face à un adversaire hors segment. */
  unranked_share: number | null;
  rows: CardRow[];
}

export interface SegmentStats {
  windows: Record<WindowKey, WindowStats>;
}

export type SignalType = 'RISING' | 'FALLING' | 'ANOMALY';

/**
 * M39 / M40. Pour ANOMALY : `u0` = p0, `u1` = U_D, `a1` = A_D, `n1` = N_D, `window` = 1.
 */
export interface Signal {
  card_id: number;
  segment: SegmentKey;
  window: number;
  type: SignalType;
  direction: 'up' | 'down';
  u0: number;
  u1: number;
  delta: number;
  rel_delta: number | null;
  z: number;
  a1: number;
  n1: number;
  /** Parties décisives non miroirs de la fenêtre du signal (base du winrate, M38). */
  games_wr: number;
  winrate: number | null;
  winrate_ci: Interval | null;
  wr_rel: number | null;
  wr_rel_ci: Interval | null;
  winrate_display: RowDisplay['winrate'];
  top100_lead: boolean;
}

export interface CardRef {
  id: number;
  name: string;
  icon: string | null; // URL `iconUrls.medium` de l'API, jamais copiée
}

export interface Snapshot {
  schema_version: number;
  D: string; // AAAA-MM-JJ
  season_id: string;
  computed_at: string; // ISO 8601 UTC
  last_run_at: string | null;
  source: 'collect' | 'j0_probe';
  /** Mode J0 : période de la sonde, pour le bandeau permanent (M42). */
  j0: { from: string; to: string; hours: number } | null;
  day_valid: boolean;
  reasons: string[];
  config_hash: string;
  git_sha: string;
  /** Seuils de §10 en vigueur, recopiés par `analyze` (relus par S4 et par le site). */
  thresholds: Record<string, number | number[] | Record<string, number> | boolean | string>;
  segment_order: SegmentKey[];
  window_order: WindowKey[];
  segments: Record<SegmentKey, SegmentStats>;
  signals: Signal[];
  cards: CardRef[];
}
