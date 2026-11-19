-- Migration 4 — Comptes pondérés des agrégats de cartes (D108, spec v2.13 : M30, M33, M37, M41 ; ARCHITECTURE §6.2).
--
-- Le plafond M30 (10 parties les plus récentes par joueur et par jour UTC) est remplacé par un poids
-- `w = min(1, PER_PLAYER_DAILY_CAP / n)` sur toutes les parties candidates du joueur ce jour-là. Les comptes
-- de `card_daily_stats` et `card_daily_totals` deviennent des **sommes de poids** (décimales), d'où :
--   1. colonnes de comptage en `numeric(14, 6)` : 6 décimales stockées (WEIGHT_DECIMALS = 6, M33) ; Postgres
--      arrondit à 6 décimales moitié loin de zéro, la règle de M33 (le code arrondit déjà avant d'écrire) ;
--   2. sommes des carrés des poids Σw², pour la taille effective de Kish `n_eff = (Σw)² / Σw²` (M37) :
--        card_daily_stats  : games_wr_w2, games_opp_out_w2
--        card_daily_totals : decks_w2, games_w2, games_opp_out_w2
--   3. `card_daily_totals.sides_capped` remplacée par `sides_raw` (entier) = nombre brut de côtés candidats du
--      segment ; part de poids retirée = 1 − decks / sides_raw (calculée par analyze, pas de colonne) ;
--   4. colonne `method` sur les deux tables = CARD_STATS_METHOD (M41) ; lignes existantes : 'recent_cap_v1' ;
--   5. invariants M33 sur valeurs stockées, tolérance WEIGHT_TOL_PER_TERM × t (1e-6 × nombre de valeurs
--      stockées additionnées des deux côtés).
--
-- Lignes existantes (méthode du plafond, 'recent_cap_v1') : converties sans perte (entiers) et cohérentes avec
-- les nouvelles colonnes (le plafond est la pondération w ∈ {0, 1}) : sides_raw = decks + sides_capped,
-- Σw² = Σw (decks_w2 = decks, games_w2 = wins + losses, games_wr_w2 = wins + losses, games_opp_out_w2 =
-- wins_opp_out + losses_opp_out). La première analyse pondérée voit leur méthode et recalcule toute la saison
-- (M41 v2.13, ARCHITECTURE §11.10).
--
-- Idempotente : chaque étape teste l'état courant ; une 2e exécution ne change rien. Une seule transaction :
-- si le bloc de vérification final échoue, rien n'est appliqué.
-- Droits : inchangés (anon garde `select` sur les deux tables, nouvelles colonnes comprises, RLS inchangée).
--
-- MODE D'EMPLOI (Supabase, SQL Editor) — ordre complet de la bascule : ARCHITECTURE §11.10.
--   0. Pré-requis : PR du code pondéré relue et prête à fusionner ; variable Actions `SITE_DATA_ENABLED`
--      passée à `false` après la publication de 03:50 ; ne pas lancer « Repair variants (D99) ». La collecte
--      (toutes les 2 h) continue : elle n'écrit pas dans ces tables (la garde de gel M27 n'y lit que max(day)).
--   1. Coller tout ce fichier dans le SQL Editor, « Run ». Attendu : « Success. No rows returned » (le bloc de
--      vérification lève une erreur et annule tout en cas de problème). Une 2e exécution est sans effet.
--   2. Lancer les deux requêtes de contrôle en fin de fichier (décommentées) : 26 colonnes attendues, 0 ligne
--      incohérente, toutes les lignes en 'recent_cap_v1'.
--   3. Ensuite seulement : fusionner la PR, puis enchaîner la suite de §11.10 dans l'heure (aperçu, publication
--      qui recalcule la saison ; arrêt après la fusion : revert de la PR, puis retour arrière SQL).
--   Retour arrière (avant toute écriture du code pondéré seulement) : ARCHITECTURE §11.10, « Retour arrière ».

begin;

-- ---------------------------------------------------------------------------
-- 1. Anciennes contraintes d'invariants (égalités exactes sur entiers) : retirées, remplacées en 5.
-- ---------------------------------------------------------------------------
alter table public.card_daily_stats  drop constraint if exists card_daily_stats_m33;
alter table public.card_daily_stats  drop constraint if exists card_daily_stats_opp_out;
alter table public.card_daily_stats  drop constraint if exists card_daily_stats_variants;
alter table public.card_daily_totals drop constraint if exists card_daily_totals_results;
alter table public.card_daily_totals drop constraint if exists card_daily_totals_unranked;
alter table public.card_daily_totals drop constraint if exists card_daily_totals_variants;

-- ---------------------------------------------------------------------------
-- 2. Comptes : integer → numeric(14, 6) (seulement les colonnes encore entières).
--    Les contraintes de colonne `>= 0` / `> 0` de la migration 2 restent valables et sont gardées.
-- ---------------------------------------------------------------------------
do $$
declare
    col record;
begin
    for col in
        select c.table_name, c.column_name
        from information_schema.columns c
        where c.table_schema = 'public'
          and c.data_type = 'integer'
          and (
              (c.table_name = 'card_daily_stats' and c.column_name in (
                  'appearances', 'mirror_appearances', 'wins', 'losses', 'draws',
                  'wins_opp_out', 'losses_opp_out', 'evo_appearances', 'hero_appearances', 'variant_known'))
              or (c.table_name = 'card_daily_totals' and c.column_name in (
                  'decks', 'sides_unranked', 'wins', 'losses', 'draws',
                  'wins_opp_out', 'losses_opp_out', 'variant_known'))
          )
    loop
        execute format('alter table public.%I alter column %I type numeric(14, 6) using %I::numeric(14, 6)',
                       col.table_name, col.column_name, col.column_name);
    end loop;
end $$;

-- ---------------------------------------------------------------------------
-- 3. Nouvelles colonnes (Σw², nombre brut de côtés, méthode), remplies pour les lignes existantes.
-- ---------------------------------------------------------------------------
alter table public.card_daily_stats  add column if not exists games_wr_w2      numeric(14, 6);
alter table public.card_daily_stats  add column if not exists games_opp_out_w2 numeric(14, 6);
alter table public.card_daily_stats  add column if not exists method           text;
alter table public.card_daily_totals add column if not exists decks_w2         numeric(14, 6);
alter table public.card_daily_totals add column if not exists games_w2         numeric(14, 6);
alter table public.card_daily_totals add column if not exists games_opp_out_w2 numeric(14, 6);
alter table public.card_daily_totals add column if not exists sides_raw        integer;
alter table public.card_daily_totals add column if not exists method           text;

-- Lignes de la méthode du plafond : w ∈ {0, 1}, donc Σw² = Σw (égalités exclues du winrate, M34).
update public.card_daily_stats  set games_wr_w2      = wins + losses                 where games_wr_w2 is null;
update public.card_daily_stats  set games_opp_out_w2 = wins_opp_out + losses_opp_out where games_opp_out_w2 is null;
update public.card_daily_stats  set method           = 'recent_cap_v1'               where method is null;
update public.card_daily_totals set decks_w2         = decks                         where decks_w2 is null;
update public.card_daily_totals set games_w2         = wins + losses                 where games_w2 is null;
update public.card_daily_totals set games_opp_out_w2 = wins_opp_out + losses_opp_out where games_opp_out_w2 is null;
update public.card_daily_totals set method           = 'recent_cap_v1'               where method is null;

-- sides_capped → sides_raw (côtés candidats = comptés + écartés), puis suppression de sides_capped.
do $$
begin
    if exists (select 1 from information_schema.columns
               where table_schema = 'public' and table_name = 'card_daily_totals'
                 and column_name = 'sides_capped') then
        update public.card_daily_totals
           set sides_raw = decks::integer + sides_capped
         where sides_raw is null;
        alter table public.card_daily_totals drop column sides_capped;
    end if;
end $$;

alter table public.card_daily_stats  alter column games_wr_w2      set not null;
alter table public.card_daily_stats  alter column games_opp_out_w2 set not null;
alter table public.card_daily_stats  alter column method           set not null;
alter table public.card_daily_totals alter column decks_w2         set not null;
alter table public.card_daily_totals alter column games_w2         set not null;
alter table public.card_daily_totals alter column games_opp_out_w2 set not null;
alter table public.card_daily_totals alter column sides_raw        set not null;
alter table public.card_daily_totals alter column method           set not null;

comment on column public.card_daily_stats.games_wr_w2 is
    'Σw² des côtés comptés dans games_wr (non miroirs ; égalités exclues, M34) ; n_eff = games_wr² / games_wr_w2 (M37, D108)';
comment on column public.card_daily_stats.games_opp_out_w2 is
    'Σw² des côtés de wins_opp_out + losses_opp_out (publié g_out_w2) ; strate « dans le segment » par différence (M44, D108)';
comment on column public.card_daily_stats.method is 'CARD_STATS_METHOD de la ligne (M41 v2.13) ; recent_cap_v1 = plafond';
comment on column public.card_daily_totals.decks_w2 is
    'Σw² des côtés comptés ; n_eff de l''usage = decks² / decks_w2 (M37, D108)';
comment on column public.card_daily_totals.games_w2 is
    'Σw² des côtés comptés gagnés ou perdus, dénominateur de ref_wr (M43) (D108)';
comment on column public.card_daily_totals.games_opp_out_w2 is
    'Σw² des côtés de wins_opp_out + losses_opp_out (M43) (D108)';
comment on column public.card_daily_totals.sides_raw is
    'Nombre brut (non pondéré) de côtés candidats du segment (M30) ; weight_removed_share = 1 − decks / sides_raw (D108)';
comment on column public.card_daily_totals.method is 'CARD_STATS_METHOD de la ligne (M41 v2.13) ; recent_cap_v1 = plafond';

-- ---------------------------------------------------------------------------
-- 4. Contraintes simples sur les nouvelles colonnes (recréées : idempotent).
-- ---------------------------------------------------------------------------
alter table public.card_daily_stats  drop constraint if exists card_daily_stats_w2_nonneg;
alter table public.card_daily_stats  add  constraint card_daily_stats_w2_nonneg
    check (games_wr_w2 >= 0 and games_opp_out_w2 >= 0);
alter table public.card_daily_totals drop constraint if exists card_daily_totals_w2_nonneg;
alter table public.card_daily_totals add  constraint card_daily_totals_w2_nonneg
    check (decks_w2 >= 0 and games_w2 >= 0 and games_opp_out_w2 >= 0 and sides_raw >= 0);
alter table public.card_daily_stats  drop constraint if exists card_daily_stats_method;
alter table public.card_daily_stats  add  constraint card_daily_stats_method check (method ~ '^[a-z0-9_]+$');
alter table public.card_daily_totals drop constraint if exists card_daily_totals_method;
alter table public.card_daily_totals add  constraint card_daily_totals_method check (method ~ '^[a-z0-9_]+$');

-- ---------------------------------------------------------------------------
-- 5. Invariants M33 (v2.13) sur valeurs stockées : |gauche − droite| ≤ WEIGHT_TOL_PER_TERM × t, avec
--    WEIGHT_TOL_PER_TERM = 1e-6 et t = nombre de valeurs stockées additionnées des deux côtés (chaque valeur
--    porte une erreur d'arrondi ≤ 5 × 10⁻⁷) ; les inégalités ont la même marge. `sides_raw`, entier exact,
--    compte comme un terme. Non vérifiés ici (sommes sur plusieurs lignes ou non linéaires, testés par
--    analyze) : Σ A = 8 × decks, emboîtement des segments, decks² / decks_w2 ≤ sides_raw.
-- ---------------------------------------------------------------------------
alter table public.card_daily_stats add constraint card_daily_stats_m33 check (
    abs(wins + losses + draws + mirror_appearances - appearances) <= 5e-6                      -- t = 5
);
alter table public.card_daily_stats add constraint card_daily_stats_opp_out check (
    wins_opp_out <= wins + 2e-6 and losses_opp_out <= losses + 2e-6                             -- t = 2
);
alter table public.card_daily_stats add constraint card_daily_stats_variants check (
    evo_appearances + hero_appearances <= variant_known + 3e-6                                  -- t = 3
    and variant_known <= appearances + 2e-6                                                     -- t = 2
);
alter table public.card_daily_stats drop constraint if exists card_daily_stats_w2;
alter table public.card_daily_stats add constraint card_daily_stats_w2 check (
    -- w ≤ 1 ⇒ Σw² ≤ Σw. Borne haute de games_wr_w2 : wins + losses + draws (valable aussi si
    -- CARD_WINRATE_EXCLUDES_DRAWS = false ; la borne stricte games_wr_w2 ≤ games_wr est testée par analyze).
    games_wr_w2 <= wins + losses + draws + 4e-6                                                 -- t = 4
    and games_opp_out_w2 <= wins_opp_out + losses_opp_out + 3e-6                                -- t = 3
    and games_opp_out_w2 <= games_wr_w2 + 2e-6                                                  -- t = 2
);

alter table public.card_daily_totals add constraint card_daily_totals_results check (
    abs(wins + losses + draws - decks) <= 4e-6                                                  -- t = 4
);
alter table public.card_daily_totals add constraint card_daily_totals_unranked check (
    sides_unranked <= decks + 2e-6                                                              -- t = 2
    and wins_opp_out + losses_opp_out <= sides_unranked + 3e-6                                  -- t = 3
);
alter table public.card_daily_totals add constraint card_daily_totals_variants check (
    variant_known <= decks + 2e-6                                                               -- t = 2
);
alter table public.card_daily_totals drop constraint if exists card_daily_totals_w2;
alter table public.card_daily_totals add constraint card_daily_totals_w2 check (
    decks <= sides_raw + 2e-6                                     -- Σw ≤ nombre de côtés (w ≤ 1), t = 2
    and decks_w2 <= decks + 2e-6                                  -- w² ≤ w, t = 2
    and games_w2 <= wins + losses + 3e-6                          -- t = 3
    and games_opp_out_w2 <= wins_opp_out + losses_opp_out + 3e-6  -- t = 3
    and games_opp_out_w2 <= games_w2 + 2e-6                       -- strate incluse, t = 2
    and games_w2 <= decks_w2 + 2e-6                               -- côtés gagnés ou perdus ⊂ côtés, t = 2
);

-- ---------------------------------------------------------------------------
-- 6. Vérification (dans la transaction : toute anomalie annule la migration entière).
-- ---------------------------------------------------------------------------
do $$
declare
    n integer;
begin
    select count(*) into n
    from information_schema.columns
    where table_schema = 'public'
      and ((table_name = 'card_daily_stats' and column_name in (
               'appearances', 'mirror_appearances', 'wins', 'losses', 'draws', 'wins_opp_out', 'losses_opp_out',
               'evo_appearances', 'hero_appearances', 'variant_known', 'games_wr_w2', 'games_opp_out_w2'))
        or (table_name = 'card_daily_totals' and column_name in (
               'decks', 'sides_unranked', 'wins', 'losses', 'draws', 'wins_opp_out', 'losses_opp_out',
               'variant_known', 'decks_w2', 'games_w2', 'games_opp_out_w2')))
      and data_type = 'numeric' and numeric_precision = 14 and numeric_scale = 6 and is_nullable = 'NO';
    if n <> 23 then
        raise exception 'migration 4 : % colonnes numeric(14, 6) non nulles au lieu de 23', n;
    end if;
    select count(*) into n
    from information_schema.columns
    where table_schema = 'public' and is_nullable = 'NO'
      and ((table_name = 'card_daily_totals' and column_name = 'sides_raw' and data_type = 'integer')
        or (table_name in ('card_daily_stats', 'card_daily_totals') and column_name = 'method'
            and data_type = 'text'));
    if n <> 3 then
        raise exception 'migration 4 : sides_raw ou method absentes ou mal typées';
    end if;
    if exists (select 1 from information_schema.columns where table_schema = 'public'
               and table_name = 'card_daily_totals' and column_name = 'sides_capped') then
        raise exception 'migration 4 : card_daily_totals.sides_capped encore présente';
    end if;
    if not has_table_privilege('anon', 'public.card_daily_stats', 'select')
       or not has_table_privilege('anon', 'public.card_daily_totals', 'select')
       or has_table_privilege('anon', 'public.card_daily_totals', 'insert')
       or has_table_privilege('anon', 'public.card_daily_stats', 'update')
       or has_table_privilege('anon', 'public.battles', 'select') then
        raise exception 'migration 4 : droits anon inattendus';
    end if;
end $$;

commit;

-- ---------------------------------------------------------------------------
-- Requêtes de contrôle, à lancer à part après la migration (lecture seule). Attendu :
-- 1re requête : 26 lignes (23 numeric, sides_raw integer, 2 × method text ; aucune ligne sides_capped) ;
-- 2e requête  : une ligne par table, `incoherent = 0`, `autre_methode = 0` avant la première analyse pondérée.
-- ---------------------------------------------------------------------------
-- select table_name, column_name, data_type, numeric_precision, numeric_scale, is_nullable
--   from information_schema.columns
--  where table_schema = 'public' and table_name in ('card_daily_stats', 'card_daily_totals')
--    and (data_type = 'numeric' or column_name in ('sides_raw', 'sides_capped', 'method'))
--  order by table_name, column_name;
--
-- select 'card_daily_totals' as t, count(*) as lignes,
--        count(*) filter (where sides_raw < decks or decks_w2 > decks) as incoherent,
--        count(*) filter (where method <> 'recent_cap_v1') as autre_methode
--   from public.card_daily_totals
-- union all
-- select 'card_daily_stats', count(*),
--        count(*) filter (where games_wr_w2 > wins + losses + draws),
--        count(*) filter (where method <> 'recent_cap_v1')
--   from public.card_daily_stats;
