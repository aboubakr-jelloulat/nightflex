CREATE SCHEMA IF NOT EXISTS torrent;

CREATE TABLE IF NOT EXISTS torrent.downloaded_movies (
    -- tmdb_id is the primary key: a movie is uniquely identified by its
    -- TMDB id. No surrogate UUID, no derived dedupe hash.
    tmdb_id INTEGER PRIMARY KEY,

    -- Movie metadata (cached from TMDB) ---
    title VARCHAR NOT NULL,
    overview TEXT,
    poster_path VARCHAR,
    release_date DATE,
    year INTEGER,
    genres VARCHAR[],                  -- native Postgres array of genre strings
    imdb_rating NUMERIC,
    cached_at TIMESTAMPTZ DEFAULT now(),

    -- --- Torrent / source info ---
    info_hash VARCHAR NOT NULL UNIQUE, -- dedupe key for the torrent/file itself
    source_type VARCHAR NOT NULL,      -- 'magnet' | 'torrent_url'
    magnet_link TEXT,
    torrent_url TEXT,

    -- --- File info ---
    file_path VARCHAR,
    file_name VARCHAR,
    status VARCHAR NOT NULL,           --    test: ["CMD-SHELL", "pg_isready -U $$POSTGRES_USER -d $$POSTGRES_DB"] 'downloading' | 'streamable' | 'complete' | 'error'
    size_bytes BIGINT,
    downloaded_bytes BIGINT DEFAULT 0,
    subtitle_files JSONB,              -- [{lang, path}, ...]
    quality VARCHAR,

    -- --- Status / retry tracking ---
    error_message TEXT,
    retry_count INTEGER DEFAULT 0,
    last_accessed_at TIMESTAMPTZ,      -- bumped on stream requests, drives 30-day cleanup
    completed_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS ix_downloaded_movies_status
    ON torrent.downloaded_movies (status);

CREATE INDEX IF NOT EXISTS ix_downloaded_movies_last_accessed_at
    ON torrent.downloaded_movies (last_accessed_at);
