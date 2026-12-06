-- Migration 5 — Témoin de bilan de saison (spec v2.16 M59, D141 (7) ; ARCHITECTURE §6.3).
--
-- Une ligne par saison dont le bilan `data/seasons/AAAA-MM.json` est **validé** (contrôles M59 (1)–(6) passés,
-- fichier commité et poussé sur `main`). Le contenu du bilan reste dans le fichier versionné : la table n'en
-- garde que l'empreinte et la trace. Elle sert à la **garde de purge** « season_summary » (M27, M59) : la purge
-- de la saison `s − 1` (season_id >= SEASON_SUMMARY_GUARD_FROM = '2026-12') attend que sa ligne existe.
-- Écrite par `tracker.season_summary` (étape (7) de M59), lue par `tracker.season_cutoff` (tracker.retention,
-- quality, analyze, collect). Jamais purgée. Coût : ≈ 24 Ko (une page de table, deux pages d'index), stable.
--
--   season_id       saison `AAAA-MM` (M32), clé primaire
--   schema          valeur `schema` du fichier (`season_summary/1`, SEASON_SUMMARY_SCHEMA)
--   content_sha256  empreinte M50 du fichier (JSON canonique sans `computed_at` ni `inputs.source`), 64 hex
--   bytes           taille du fichier commité (≤ SEASON_SUMMARY_MAX_BYTES, contrôlé par le code, pas ici)
--   source          'archive_replay' : seul chemin de calcul du bilan (D141 (3), Q64)
--   last_run_id     `run_id` du passage `last_run` (M50) ; pas de clé étrangère : la ligne reste valable si
--                   le passage est rejoué dans une autre base
--   last_run_started_at  `started_at` de ce passage (contrôle M59 (2), relisible sans jointure)
--   validated_at    instant d'écriture du témoin (après le push du fichier)
--   git_commit      commit de `main` qui contient le fichier validé (40 hex)
--
-- Remplacer un bilan validé (décision `D…`, M59) : nouveau calcul, nouveaux contrôles, puis `upsert` de la
-- ligne ; l'ancien fichier reste dans l'historique git.
--
-- Droits : RLS activée, **aucune politique** ; tous droits retirés à `anon` et `authenticated` (Supabase leur
-- accorde par défaut les tables nouvelles de `public`). Le site ne lit jamais la base (ARCHITECTURE §11.1).
-- Le code écrit par `SUPABASE_DB_URL` (rôle propriétaire, non soumis à la RLS).
--
-- Idempotente (`if not exists`, droits rejoués) ; une transaction ; le bloc de vérification final annule tout
-- en cas d'écart.
--
-- MODE D'EMPLOI (Supabase, SQL Editor ; à appliquer par l'humain, avant la fusion du code qui lit la table) :
--   1. Coller tout ce fichier, « Run ». Attendu : « Success. No rows returned ». Une 2e exécution est sans effet.
--   2. Contrôle (décommenter en fin de fichier) : 9 colonnes, RLS activée, 0 politique, `anon` sans droit.
--   Ordre : cette migration **avant** la fusion de T64/T65 (le code de la garde lit la table ; sans elle,
--   `tracker.retention` échouerait sans rien purger, sens prudent, mais le passage serait en échec).

begin;

create table if not exists public.season_summary (
    season_id           text        primary key check (season_id ~ '^[0-9]{4}-(0[1-9]|1[0-2])$'),
    schema              text        not null check (schema ~ '^season_summary/[0-9]+$'),
    content_sha256      text        not null check (content_sha256 ~ '^[0-9a-f]{64}$'),
    bytes               integer     not null check (bytes > 0),
    source              text        not null check (source = 'archive_replay'),
    last_run_id         bigint      not null check (last_run_id > 0),
    last_run_started_at timestamptz not null,
    validated_at        timestamptz not null,
    git_commit          text        not null check (git_commit ~ '^[0-9a-f]{40}$')
);

alter table public.season_summary enable row level security;
revoke all on public.season_summary from anon, authenticated;

-- ---------------------------------------------------------------------------
-- Vérification : sinon tout est annulé.
-- ---------------------------------------------------------------------------
do $$
declare
    n_cols integer;
begin
    select count(*) into n_cols
    from information_schema.columns
    where table_schema = 'public' and table_name = 'season_summary'
      and column_name in ('season_id', 'schema', 'content_sha256', 'bytes', 'source', 'last_run_id',
                          'last_run_started_at', 'validated_at', 'git_commit');
    if n_cols <> 9 then
        raise exception 'season_summary : % colonnes attendues sur 9', n_cols;
    end if;
    if not (select relrowsecurity from pg_class where oid = 'public.season_summary'::regclass) then
        raise exception 'season_summary : RLS non activée';
    end if;
    if exists (select 1 from pg_policies where schemaname = 'public' and tablename = 'season_summary') then
        raise exception 'season_summary : aucune politique attendue';
    end if;
    if exists (select 1 from pg_roles where rolname = 'anon')
       and (has_table_privilege('anon', 'public.season_summary', 'select')
            or has_table_privilege('anon', 'public.season_summary', 'insert')) then
        raise exception 'season_summary : anon ne doit avoir aucun droit';
    end if;
end $$;

commit;

-- Contrôle après application (lecture seule) :
-- select column_name, data_type, is_nullable from information_schema.columns
--   where table_schema = 'public' and table_name = 'season_summary' order by ordinal_position;
-- select relrowsecurity from pg_class where oid = 'public.season_summary'::regclass;               -- true
-- select count(*) from pg_policies where tablename = 'season_summary';                             -- 0
-- select has_table_privilege('anon', 'public.season_summary', 'select');                           -- false
