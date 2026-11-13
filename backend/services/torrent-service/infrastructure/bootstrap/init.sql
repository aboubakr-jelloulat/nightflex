CREATE SCHEMA IF NOT EXISTS torrent;

CREATE TABLE IF NOT EXISTS torrent.downloaded_movies (
    -- tmdb_id is the primary key: a movie is uniquely identified by its
    -- TMDB id. No surrogate UUID, no derived dedupe hash.
    tmdb_id INTEGER PRIMARY KEY,

    -- Movie identity ---
    title VARCHAR NOT NULL,
    year INTEGER,

    -- --- Torrent / source info ---
    source_type VARCHAR NOT NULL,      -- 'magnet' | 'torrent_url'
    magnet_link TEXT,
    torrent_url TEXT,

    -- --- File info ---
    file_path VARCHAR,
    file_name VARCHAR,
    status VARCHAR NOT NULL,           -- 'downloading' | 'streamable' | 'complete' | 'error'
    size_bytes BIGINT,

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
