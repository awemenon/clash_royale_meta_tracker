-- Agrégats de cartes (spec v2.5 §10, M28–M34, M41 ; comptes de M43/M44) et accès anonyme limité aux agrégats (§5.1, Q20, D54).
-- Écrites par `python -m tracker.analyze` (rôle propriétaire, RLS non appliquée). Jamais purgées (D31, M41).
-- Le rôle `anon` ne lit plus que des agrégats : `card_daily_stats`, `card_daily_totals`, `quality_daily`.
-- Les tables brutes (`battles`, `players`, `player_rankings`, `collection_runs`) lui sont fermées.

begin;

-- ---------------------------------------------------------------------------
-- card_daily_stats : une ligne par (saison, jour UTC, segment, carte) ayant au moins une apparition (M33)
-- ---------------------------------------------------------------------------
create table if not exists public.card_daily_stats (
    season_id           text        not null,                          -- AAAA-MM (M32)
    day                 date        not null,                          -- jour UTC de battle_time
    segment             smallint    not null,                          -- borne de SEGMENT_BOUNDS (M2)
    card_id             integer     not null,                          -- id API, variantes fusionnées (M31)
    appearances         integer     not null check (appearances > 0),  -- A
    mirror_appearances  integer     not null check (mirror_appearances >= 0),  -- Mi (M34)
    wins                integer     not null check (wins >= 0),
    losses              integer     not null check (losses >= 0),
    draws               integer     not null check (draws >= 0),
    -- v2.5 (D56) : victoires et défaites non miroirs face à un adversaire hors segment
    -- (rang stocké vide ou > segment), base de la référence stratifiée M44
    wins_opp_out        integer     not null check (wins_opp_out >= 0),
    losses_opp_out      integer     not null check (losses_opp_out >= 0),
    evo_appearances     integer     not null check (evo_appearances >= 0),
    hero_appearances    integer     not null check (hero_appearances >= 0),
    variant_known       integer     not null check (variant_known >= 0),
    partial_day         boolean     not null,                          -- jour du reset (M32)
    hours               smallint    not null check (hours between 1 and 24),
    config_hash         text        not null,
    computed_at         timestamptz not null,
    primary key (season_id, day, segment, card_id),
    constraint card_daily_stats_m33 check (wins + losses + draws + mirror_appearances = appearances),
    constraint card_daily_stats_opp_out check (wins_opp_out <= wins and losses_opp_out <= losses),
    constraint card_daily_stats_variants check (
        evo_appearances + hero_appearances <= variant_known and variant_known <= appearances
    )
);

-- ---------------------------------------------------------------------------
-- card_daily_totals : une ligne par (saison, jour UTC, segment) (M33, M41)
-- `wins`, `losses`, `draws` : résultats de **tous** les decks comptés (aucune exclusion de miroir) ;
-- `*_opp_out` et `sides_unranked` : côtés comptés face à un adversaire hors segment (M33 v2.5,
-- non emboîté d'un segment à l'autre). Base du winrate de référence M43 (D56).
-- `variant_known` : decks comptés avec `variants_x` renseigné (mesure de calibration §10.9).
-- ---------------------------------------------------------------------------
create table if not exists public.card_daily_totals (
    season_id       text        not null,
    day             date        not null,
    segment         smallint    not null,
    decks           integer     not null check (decks >= 0),
    sides_capped    integer     not null check (sides_capped >= 0),   -- M30
    sides_unranked  integer     not null check (sides_unranked >= 0), -- M33 : adversaire hors segment
    wins            integer     not null check (wins >= 0),
    losses          integer     not null check (losses >= 0),
    draws           integer     not null check (draws >= 0),
    wins_opp_out    integer     not null check (wins_opp_out >= 0),
    losses_opp_out  integer     not null check (losses_opp_out >= 0),
    variant_known   integer     not null check (variant_known >= 0),  -- decks avec variants_x renseigné
    partial_day     boolean     not null,
    hours           smallint    not null check (hours between 1 and 24),
    config_hash     text        not null,
    computed_at     timestamptz not null,
    primary key (season_id, day, segment),
    constraint card_daily_totals_results check (wins + losses + draws = decks),
    constraint card_daily_totals_unranked check (
        sides_unranked <= decks and wins_opp_out + losses_opp_out <= sides_unranked
    ),
    constraint card_daily_totals_variants check (variant_known <= decks)
);

create index if not exists card_daily_stats_day_idx on public.card_daily_stats (day);
create index if not exists card_daily_totals_day_idx on public.card_daily_totals (day);

-- ---------------------------------------------------------------------------
-- RLS et droits : anon ne lit que les agrégats (Q20). Aucune politique d'écriture.
-- ---------------------------------------------------------------------------
alter table public.card_daily_stats  enable row level security;
alter table public.card_daily_totals enable row level security;

create policy anon_read_card_daily_stats  on public.card_daily_stats  for select to anon using (true);
create policy anon_read_card_daily_totals on public.card_daily_totals for select to anon using (true);

-- Tables brutes fermées à anon (la migration MVP lui accordait la lecture, plan v0.4 abandonné).
drop policy if exists anon_read_collection_runs on public.collection_runs;
drop policy if exists anon_read_player_rankings on public.player_rankings;
drop policy if exists anon_read_battles         on public.battles;
revoke all on public.collection_runs, public.players, public.player_rankings, public.battles
    from anon, authenticated;

revoke all on public.card_daily_stats, public.card_daily_totals from anon, authenticated;
grant usage on schema public to anon;
grant select on public.card_daily_stats, public.card_daily_totals, public.quality_daily to anon;

commit;
