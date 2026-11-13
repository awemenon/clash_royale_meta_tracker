-- Schéma MVP — Clash Royale Meta Tracker (spec v1.2 §5, D6 schéma compact).
-- À appliquer sur le projet Supabase (L7) : SQL Editor, ou `supabase db push`.
-- Les écritures passent par SUPABASE_DB_URL (rôle propriétaire : RLS non appliquée).
-- La future clé anon (Vercel, v0.4) n'a que la lecture, via les politiques RLS ci-dessous.
-- D19 : toutes les colonnes de tag joueur sont en COLLATE "C" (ordre des octets = tri natif
-- des chaînes Python, M8), quelle que soit la collation par défaut de la base.

begin;

-- ---------------------------------------------------------------------------
-- collection_runs : une ligne par passage (M17–M25)
-- ---------------------------------------------------------------------------
create table if not exists public.collection_runs (
    run_id                 integer generated always as identity primary key,
    trigger                text        not null check (trigger in ('schedule', 'manual')),
    scheduled_at           timestamptz,
    started_at             timestamptz not null,
    finished_at            timestamptz,
    status                 text        not null default 'running'
                           check (status in ('running', 'ok', 'degraded', 'failed', 'abandoned')),
    git_sha                text,
    config_hash            text,
    season_id              text,
    ranking_size           integer,
    players_targeted       integer,
    players_ok             integer,
    players_404            integer,
    players_error          integer,
    players_new            integer,
    players_entered        integer,
    players_left           integer,
    players_log_full       integer,
    players_gap_probable   integer,
    requests_total         integer,
    http_attempts          integer,
    http_429               integer,
    http_5xx               integer,
    http_timeout           integer,
    retries_total          integer,
    entries_seen           integer,
    rejected_other_mode    integer,
    rejected_not_1v1       integer,
    rejected_malformed     integer,
    retained_seen          integer,
    battles_new            integer,
    battles_dup_intra_run  integer,
    battles_dup_prev_runs  integer,
    cross_seen             integer,
    merge_conflicts        integer,
    quasi_duplicates       integer,
    missed_battles_est     double precision,
    cron_delay_s           integer,
    duration_s             double precision,
    db_size_bytes          bigint,
    db_size_pct            double precision,
    archive_ref            text,
    archive_bytes          bigint,
    -- ajouts d'architecture : rapprochement exécutions GitHub ↔ lignes (critère MVP « aucun trou non signalé »)
    gh_run_id              bigint,
    gh_run_attempt         smallint,
    job_started_at         timestamptz,                                 -- 1re étape du job (M22, M23)
    job_finished_at        timestamptz,                                 -- D20 : étape finale if: always() (M23)
    notes                  jsonb       not null default '{}'::jsonb
);
create index if not exists collection_runs_started_at_idx on public.collection_runs (started_at);

-- ---------------------------------------------------------------------------
-- players : table technique, AUCUNE donnée de profil (pas de nom, clan, trophées)
-- ---------------------------------------------------------------------------
create table if not exists public.players (
    tag                    text collate "C" primary key,
    last_battle_time_seen  timestamptz,                                  -- M20, tout mode
    last_fetch_run_id      integer references public.collection_runs (run_id),
    first_seen_run_id      integer references public.collection_runs (run_id)
);

-- ---------------------------------------------------------------------------
-- player_rankings : classement de chaque passage (M1, M15, M24)
-- ---------------------------------------------------------------------------
create table if not exists public.player_rankings (
    run_id   integer  not null references public.collection_runs (run_id),
    rank     smallint not null,
    tag      text     collate "C" not null,
    rating   integer,                                                   -- eloRating [J0]
    primary key (run_id, rank)
);

-- ---------------------------------------------------------------------------
-- battles : une ligne par combat retenu et dédupliqué (M7–M15, D6)
-- ---------------------------------------------------------------------------
create table if not exists public.battles (
    battle_id     bigint      primary key,                              -- M9
    battle_time   timestamptz not null,                                 -- M8, UTC à la seconde
    battle_type   text        not null,                                 -- valeur brute de `type` (M7)
    tag_a         text        collate "C" not null,                    -- D19 : tag_a < tag_b en octets (M8)
    tag_b         text        collate "C" not null,
    crowns_a      smallint    not null,
    crowns_b      smallint    not null,
    winner        smallint    not null check (winner in (0, 1, 2)),
    deck_a        integer[]   not null check (cardinality(deck_a) = 8), -- triés (M8)
    deck_b        integer[]   not null check (cardinality(deck_b) = 8),
    deck_hash_a   bigint      not null,                                 -- M13
    deck_hash_b   bigint      not null,
    levels_a      bigint,                                               -- M14, 5 bits × 8, vide si inconnu
    levels_b      bigint,
    variants_a    integer,                                              -- M14, 2 bits × 8
    variants_b    integer,
    tower_a       integer,
    tower_b       integer,
    rank_a        smallint,                                             -- M10, M15
    rank_b        smallint,
    seen_by_a     boolean     not null default false,
    seen_by_b     boolean     not null default false,
    first_run_id  integer     not null references public.collection_runs (run_id),
    constraint battles_tag_order check (tag_a < tag_b),
    constraint battles_winner_crowns check (
        (winner = 0 and crowns_a = crowns_b)
        or (winner = 1 and crowns_a > crowns_b)
        or (winner = 2 and crowns_b > crowns_a)
    )
);
-- Index unique en plus de la clé primaire : lectures par jour (M26, v0.2) et
-- fenêtre de recherche des quasi-doublons (M12 : battle_time ≥ borne, puis jointure sur les tags).
create index if not exists battles_battle_time_idx on public.battles (battle_time);

-- ---------------------------------------------------------------------------
-- quality_daily : agrégat de qualité quotidien (M26), écrit par `python -m tracker.quality`
-- (table plutôt que vue : les créneaux manqués et days_to_warn se calculent en Python)
-- ---------------------------------------------------------------------------
create table if not exists public.quality_daily (
    day                      date primary key,                          -- jour UTC
    runs_expected            smallint not null,
    runs_ok                  smallint not null,
    runs_degraded            smallint not null,
    runs_failed              smallint not null,
    runs_abandoned           smallint not null,
    slots_missed             smallint not null,
    calendar_gaps            smallint not null,                         -- écarts > COLLECT_MAX_GAP_H
    coverage_min             double precision,
    coverage_avg             double precision,
    gap_player_rate          double precision,
    missed_battles_est       double precision,
    missed_battle_rate       double precision,
    battles_by_battle_day    integer,
    battles_by_collect_day   integer,
    quasi_duplicates         integer not null default 0,
    merge_conflicts          integer not null default 0,
    db_size_bytes            bigint,
    days_to_warn             double precision,
    actions_minutes_projected double precision,
    is_valid                 boolean not null,
    reasons                  jsonb   not null default '[]'::jsonb,      -- critères M26 non remplis
    computed_at              timestamptz not null default now()
);

-- ---------------------------------------------------------------------------
-- RLS : lecture seule pour anon (site v0.4). Aucune politique d'écriture.
-- `players` reste fermée (table technique, inutile au site).
-- ---------------------------------------------------------------------------
alter table public.collection_runs enable row level security;
alter table public.players         enable row level security;
alter table public.player_rankings enable row level security;
alter table public.battles         enable row level security;
alter table public.quality_daily   enable row level security;

create policy anon_read_collection_runs on public.collection_runs for select to anon using (true);
create policy anon_read_player_rankings on public.player_rankings for select to anon using (true);
create policy anon_read_battles         on public.battles         for select to anon using (true);
create policy anon_read_quality_daily   on public.quality_daily   for select to anon using (true);

-- Privilèges explicites (Supabase accorde par défaut tout à anon/authenticated sur public ;
-- on ne garde que la lecture, et rien sur players).
revoke all on public.collection_runs, public.players, public.player_rankings,
              public.battles, public.quality_daily from anon, authenticated;
grant usage on schema public to anon;
grant select on public.collection_runs, public.player_rankings,
                public.battles, public.quality_daily to anon;

commit;
