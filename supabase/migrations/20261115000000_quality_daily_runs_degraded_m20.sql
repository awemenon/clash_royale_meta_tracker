-- Spec v2.7 (M26, D65 (2), Q25) : passages `degraded` par les seules bornes M20 (`GAP_PLAYER_RATE_MAX`,
-- `MISSED_BATTLE_RATE_MAX`, lues dans `collection_runs.notes.thresholds`), comptés avec `runs_ok` pour le
-- jour valide : `runs_ok + runs_degraded_m20 >= COLLECT_RUNS_PER_DAY_MIN`. Écrite par `python -m tracker.quality`.
-- Les lignes antérieures prennent 0 (règle v2.6). Les droits `anon` (lecture de la table) couvrent la colonne.

begin;

alter table public.quality_daily
    add column if not exists runs_degraded_m20 smallint not null default 0;

alter table public.quality_daily
    add constraint quality_daily_runs_degraded_m20_range
    check (runs_degraded_m20 >= 0 and runs_degraded_m20 <= runs_degraded);

commit;
