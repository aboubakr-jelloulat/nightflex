BEGIN;

DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = 'social' AND table_name = 'comments' AND column_name = 'movie_id'
    ) AND EXISTS (SELECT 1 FROM social.comments) THEN
        RAISE EXCEPTION 'Cannot migrate social.comments.movie_id UUID values to TMDB IDs automatically. Export or remove those comments first.';
    END IF;
END $$;

ALTER TABLE social.comments ADD COLUMN IF NOT EXISTS tmdb_id INTEGER;
ALTER TABLE social.comments DROP COLUMN IF EXISTS movie_id;
ALTER TABLE social.comments ALTER COLUMN tmdb_id SET NOT NULL;
DROP INDEX IF EXISTS social.idx_comments_movie_id;
CREATE INDEX IF NOT EXISTS idx_comments_tmdb_id ON social.comments (tmdb_id);

COMMIT;
