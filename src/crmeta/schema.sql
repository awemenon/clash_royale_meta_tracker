-- Clash Royale Meta Tracker — Phase 1 schema (raw, deduplicated collection).
-- Idempotent: safe to run on every start.

CREATE TABLE IF NOT EXISTS collection_runs (
    run_id            BIGSERIAL PRIMARY KEY,
    started_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    finished_at       TIMESTAMPTZ,
    ranking_source    TEXT NOT NULL,
    location_id       TEXT NOT NULL,
    players_requested INT,
    players_ok        INT,
    players_failed    INT,
    battles_seen      INT,
    battles_new       INT,
    api_requests      INT,
    status            TEXT NOT NULL DEFAULT 'running',  -- running | ok | partial | failed
    error             TEXT
);

CREATE TABLE IF NOT EXISTS players (
    player_tag  TEXT PRIMARY KEY,
    name        TEXT,
    exp_level   INT,
    clan_tag    TEXT,
    clan_name   TEXT,
    last_seen   TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- One row per player per collection run: ranking history (Top 100 / 500 / 1000 segmentation).
CREATE TABLE IF NOT EXISTS ranking_snapshots (
    run_id       BIGINT NOT NULL REFERENCES collection_runs(run_id),
    snapshot_at  TIMESTAMPTZ NOT NULL,
    player_tag   TEXT NOT NULL,
    rank         INT NOT NULL,
    elo_rating   INT,
    trophies     INT,
    PRIMARY KEY (run_id, player_tag)
);
CREATE INDEX IF NOT EXISTS ranking_snapshots_tag_idx ON ranking_snapshots (player_tag, snapshot_at);

CREATE TABLE IF NOT EXISTS cards (
    card_id             INT PRIMARY KEY,
    name                TEXT NOT NULL,
    rarity              TEXT,
    elixir_cost         INT,
    max_level           INT,
    max_evolution_level INT,
    is_support          BOOLEAN NOT NULL DEFAULT FALSE,
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- One row per real match (deduplicated). `raw` keeps the original API entry
-- (canonical orientation, iconUrls stripped) so everything can be recomputed.
CREATE TABLE IF NOT EXISTS battles (
    battle_id            TEXT PRIMARY KEY,
    battle_time          TIMESTAMPTZ NOT NULL,
    battle_type          TEXT NOT NULL,
    game_mode_id         BIGINT,
    game_mode_name       TEXT,
    arena_id             BIGINT,
    arena_name           TEXT,
    league_number        INT,
    deck_selection       TEXT,
    is_ladder_tournament BOOLEAN,
    team_size            SMALLINT NOT NULL,
    first_seen_run_id    BIGINT REFERENCES collection_runs(run_id),
    first_seen_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    raw                  JSONB NOT NULL
);
CREATE INDEX IF NOT EXISTS battles_time_idx ON battles (battle_time);
CREATE INDEX IF NOT EXISTS battles_type_time_idx ON battles (battle_type, battle_time);

CREATE TABLE IF NOT EXISTS battle_participants (
    battle_id         TEXT NOT NULL REFERENCES battles(battle_id) ON DELETE CASCADE,
    player_tag        TEXT NOT NULL,
    side              SMALLINT NOT NULL,
    crowns            SMALLINT NOT NULL,
    result            TEXT NOT NULL CHECK (result IN ('win', 'loss', 'draw')),
    starting_trophies INT,
    trophy_change     INT,
    elixir_leaked     REAL,
    deck_hash         TEXT,
    PRIMARY KEY (battle_id, player_tag)
);
CREATE INDEX IF NOT EXISTS battle_participants_tag_idx ON battle_participants (player_tag);
CREATE INDEX IF NOT EXISTS battle_participants_deck_idx ON battle_participants (deck_hash);

-- Normalized deck: 8 rows per participant (frequency / co-occurrence friendly).
CREATE TABLE IF NOT EXISTS battle_cards (
    battle_id       TEXT NOT NULL,
    player_tag      TEXT NOT NULL,
    card_id         INT NOT NULL,
    slot            SMALLINT NOT NULL,
    card_level      INT,
    evolution_level SMALLINT,
    PRIMARY KEY (battle_id, player_tag, card_id),
    FOREIGN KEY (battle_id, player_tag) REFERENCES battle_participants(battle_id, player_tag) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS battle_cards_card_idx ON battle_cards (card_id);

-- Tower troops (Tower Princess, Cannoneer, ...), kept apart from the 8-card deck.
CREATE TABLE IF NOT EXISTS battle_support_cards (
    battle_id   TEXT NOT NULL,
    player_tag  TEXT NOT NULL,
    card_id     INT NOT NULL,
    card_level  INT,
    PRIMARY KEY (battle_id, player_tag, card_id),
    FOREIGN KEY (battle_id, player_tag) REFERENCES battle_participants(battle_id, player_tag) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS decks (
    deck_hash     TEXT PRIMARY KEY,
    card_ids      INT[] NOT NULL,
    first_seen_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Which tracked player's battlelog contained which battle, and when we first saw it.
-- Drives the "10 most recent battles of the day per player" sampling rule.
CREATE TABLE IF NOT EXISTS battle_observations (
    battle_id     TEXT NOT NULL REFERENCES battles(battle_id) ON DELETE CASCADE,
    observer_tag  TEXT NOT NULL,
    run_id        BIGINT REFERENCES collection_runs(run_id),
    observed_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (battle_id, observer_tag)
);
CREATE INDEX IF NOT EXISTS battle_observations_observer_idx ON battle_observations (observer_tag);

-- Sampling rule from the spec: for each tracked player, UTC day and battle type,
-- the 10 most recent battles (per type so that casual modes don't crowd out ranked). A battle sampled by both players appears once.
-- Everything else stays in `battles` (raw data is never discarded).
CREATE OR REPLACE VIEW v_sampled_battles AS
WITH ranked AS (
    SELECT o.observer_tag,
           b.battle_id,
           b.battle_type,
           b.battle_time,
           (b.battle_time AT TIME ZONE 'UTC')::date AS battle_date,
           row_number() OVER (
               PARTITION BY o.observer_tag, b.battle_type, (b.battle_time AT TIME ZONE 'UTC')::date
               ORDER BY b.battle_time DESC, b.battle_id
           ) AS rn
    FROM battle_observations o
    JOIN battles b USING (battle_id)
)
SELECT DISTINCT ON (battle_id) battle_id, battle_type, battle_time, battle_date
FROM ranked
WHERE rn <= 10
ORDER BY battle_id;
