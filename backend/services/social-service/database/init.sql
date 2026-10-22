CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE SCHEMA IF NOT EXISTS social;

CREATE TABLE social.watch_history (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL,
    tmdb_id INTEGER NOT NULL,
    movie_title VARCHAR,
    movie_poster_path VARCHAR,
    magnet_uri TEXT,
    torrent_url TEXT,
    progress_seconds INTEGER NOT NULL DEFAULT 0,
    movie_duration_seconds INTEGER NOT NULL,
    completed BOOLEAN NOT NULL DEFAULT false,
    last_watched_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_watch_history_user_movie UNIQUE (user_id, tmdb_id)
);

CREATE INDEX idx_watch_history_user_id ON social.watch_history (user_id);

CREATE TABLE social.comments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL,
    username VARCHAR NOT NULL,
    tmdb_id INTEGER NOT NULL,
    content TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX idx_comments_tmdb_id ON social.comments (tmdb_id);
CREATE INDEX idx_comments_user_id ON social.comments (user_id);

CREATE TABLE social.saved_movies (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL,
    tmdb_id INTEGER NOT NULL,
    movie_title VARCHAR,
    movie_poster_path VARCHAR,
    magnet_uri TEXT,
    torrent_url TEXT,
    CONSTRAINT uq_saved_movies_user_tmdb UNIQUE (user_id, tmdb_id)
);

CREATE INDEX idx_saved_movies_user_id ON social.saved_movies (user_id);

CREATE TABLE social.deleted_accounts (
    user_id UUID PRIMARY KEY
);

CREATE OR REPLACE FUNCTION social.set_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_comments_updated_at
BEFORE UPDATE ON social.comments
FOR EACH ROW
EXECUTE FUNCTION social.set_updated_at();

CREATE OR REPLACE FUNCTION social.reject_deleted_account()
RETURNS TRIGGER AS $$
BEGIN
    PERFORM pg_advisory_xact_lock(hashtextextended(NEW.user_id::text, 0));

    IF EXISTS (SELECT 1 FROM social.deleted_accounts WHERE user_id = NEW.user_id) THEN
        RAISE EXCEPTION 'Account deleted' USING ERRCODE = '23514';
    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER reject_deleted_account
BEFORE INSERT OR UPDATE ON social.comments
FOR EACH ROW
EXECUTE FUNCTION social.reject_deleted_account();

CREATE TRIGGER reject_deleted_account
BEFORE INSERT OR UPDATE ON social.saved_movies
FOR EACH ROW
EXECUTE FUNCTION social.reject_deleted_account();

CREATE TRIGGER reject_deleted_account
BEFORE INSERT OR UPDATE ON social.watch_history
FOR EACH ROW
EXECUTE FUNCTION social.reject_deleted_account();
