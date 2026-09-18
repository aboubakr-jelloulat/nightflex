import { useEffect, useMemo, useRef, useState, type SyntheticEvent } from 'react';
import { Link, useLocation, useParams } from 'react-router-dom';
import { useAuth } from '../../../hooks/auth/useAuth';
import { getProfile, type Profile } from '../../profile/api';
import type { BrowseMovie } from '../../browse/api';
import { isMovieSaved, toggleSavedMovie, userIdFromAccessToken } from '../../browse/api';
import { CommentsSection } from '../components/CommentsSection';
import {
  createWatchHistory,
  getExistingWatchHistory,
  isSocialMovieId,
  startStreaming,
  streamUrl,
  type WatchHistoryEntry,
  updateWatchHistory,
} from '../api';
import '../watch.css';

interface LocationState {
  movie?: BrowseMovie;
}

function readSavedMovie(movieId: string | undefined): BrowseMovie | null {
  if (!movieId) return null;
  try {
    const item = sessionStorage.getItem(`nightflex:watch-movie:${movieId}`);
    return item ? JSON.parse(item) as BrowseMovie : null;
  } catch {
    return null;
  }
}

function durationLabel(seconds: number | null): string | null {
  if (!seconds || !Number.isFinite(seconds)) return null;
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  return hours ? `${hours}h ${minutes}m` : `${minutes}m`;
}

function SaveMovieButton({ movie }: { movie: BrowseMovie }) {
  const [saved, setSaved] = useState(() => isMovieSaved(movie));

  const handleSave = () => {
    setSaved(toggleSavedMovie(movie));
  };

  return (
    <button className="watch-save-action" type="button" onClick={handleSave} aria-pressed={saved}>
      <span aria-hidden="true">{saved ? '✓' : '▱'}</span>
      {saved ? 'Saved' : 'Save'}
    </button>
  );
}

export function Watch() {
  const { movieId } = useParams();
  const location = useLocation();
  const { accessToken, isAuthenticated } = useAuth();
  const videoRef = useRef<HTMLVideoElement>(null);
  const lastPersistedSecondRef = useRef(0);
  const startKeyRef = useRef<string | null>(null);
  const [jobId, setJobId] = useState<string | null>(null);
  const [streamState, setStreamState] = useState<'starting' | 'waiting' | 'ready' | 'playing' | 'error'>('starting');
  const [streamError, setStreamError] = useState<string | null>(null);
  const [bufferProgress, setBufferProgress] = useState(0);
  const [profile, setProfile] = useState<Profile | null>(null);
  const [history, setHistory] = useState<WatchHistoryEntry | null>(null);
  const [videoDuration, setVideoDuration] = useState<number | null>(null);

  const movie = useMemo(() => {
    const fromState = (location.state as LocationState | null)?.movie;
    return fromState ?? readSavedMovie(movieId);
  }, [location.state, movieId]);
  const userId = userIdFromAccessToken(accessToken);
  const socialMovieId = isSocialMovieId(movie?.id) ? movie.id : null;

  useEffect(() => {
    let cancelled = false;
    if (!isAuthenticated) {
      setProfile(null);
      return () => { cancelled = true; };
    }
    void getProfile().then((data) => {
      if (!cancelled) setProfile(data);
    }).catch(() => {
      if (!cancelled) setProfile(null);
    });
    return () => { cancelled = true; };
  }, [isAuthenticated]);

  useEffect(() => {
    let cancelled = false;
    if (!userId || !socialMovieId) {
      setHistory(null);
      return () => { cancelled = true; };
    }
    void getExistingWatchHistory(userId, socialMovieId).then((entry) => {
      if (!cancelled) setHistory(entry);
    }).catch(() => {
      if (!cancelled) setHistory(null);
    });
    return () => { cancelled = true; };
  }, [socialMovieId, userId]);

  useEffect(() => {
    if (!movie) {
      startKeyRef.current = null;
      setJobId(null);
      setStreamState('error');
      setStreamError('Movie details are unavailable. Return to Browse and select a title to watch.');
      return;
    }
    if (!movie.tmdbId || !movie.posterUrl || (!movie.magnet && !movie.torrentUrl)) {
      startKeyRef.current = null;
      setJobId(null);
      setStreamState('error');
      setStreamError('This title does not have an available stream yet.');
      return;
    }

    const streamKey = `${movie.tmdbId}:${movie.magnet ?? movie.torrentUrl}`;
    if (startKeyRef.current === streamKey) return;
    startKeyRef.current = streamKey;
    let cancelled = false;
    setJobId(null);
    setBufferProgress(0);
    setStreamState('starting');
    setStreamError(null);

    void startStreaming(movie).then((job) => {
      if (cancelled) return;
      setJobId(job.job_id);
      setStreamState('waiting');
    }).catch(() => {
      if (!cancelled) {
        setStreamState('error');
        setStreamError('We couldn’t prepare this movie. Please try another available title.');
      }
    });

    return () => { cancelled = true; };
  }, [movie]);

  useEffect(() => {
    if (!jobId || streamState !== 'waiting') return;

    // The existing backend holds the video request until it is streamable,
    // but does not expose a progress endpoint. This is intentionally a
    // visual preparation indicator—not a download measurement.
    const timer = window.setInterval(() => {
      setBufferProgress((current) => {
        const increment = current < 50 ? 5 : current < 75 ? 3 : 1;
        return Math.min(92, current + increment);
      });
    }, 900);
    return () => window.clearInterval(timer);
  }, [jobId, streamState]);

  useEffect(() => {
    if (!history || !videoRef.current || !Number.isFinite(history.progress_seconds)) return;
    const video = videoRef.current;
    if (history.progress_seconds > 0 && history.progress_seconds < video.duration) {
      video.currentTime = history.progress_seconds;
    }
  }, [history, videoDuration]);

  const persistProgress = async (completed: boolean) => {
    const video = videoRef.current;
    if (!video || !userId || !socialMovieId || !movie || !Number.isFinite(video.duration) || video.duration <= 0) return;
    const progressSeconds = Math.max(0, Math.floor(video.currentTime));
    const durationSeconds = Math.max(1, Math.floor(video.duration));
    try {
      if (history) {
        const updated = await updateWatchHistory(history.id, { progressSeconds, completed });
        setHistory(updated);
      } else {
        const created = await createWatchHistory({
          userId,
          movieId: socialMovieId,
          movieTitle: movie.title,
          posterPath: movie.posterUrl,
          progressSeconds,
          durationSeconds,
          completed,
        });
        setHistory(created);
      }
    } catch {
      // Progress persistence is non-blocking: playback should never be interrupted.
    }
  };

  const onLoadedMetadata = (event: SyntheticEvent<HTMLVideoElement>) => {
    setVideoDuration(event.currentTarget.duration);
    if (history && history.progress_seconds > 0 && history.progress_seconds < event.currentTarget.duration) {
      event.currentTarget.currentTime = history.progress_seconds;
    }
  };

  const onTimeUpdate = () => {
    const currentTime = videoRef.current?.currentTime ?? 0;
    if (currentTime - lastPersistedSecondRef.current >= 15) {
      lastPersistedSecondRef.current = currentTime;
      void persistProgress(false);
    }
  };

  const attemptPlayback = () => {
    const video = videoRef.current;
    if (!video) return;
    void video.play()
      .then(() => setStreamState('playing'))
      .catch(() => setStreamState('ready'));
  };

  const playerTitle = streamState === 'starting'
    ? 'Preparing your movie'
    : streamState === 'waiting'
      ? `Buffering stream — ${bufferProgress}%`
      : streamState === 'ready'
        ? 'Your stream is ready to play'
        : null;

  if (!movie) {
    return (
      <section className="watch-page watch-page--missing">
        <h1>Movie not selected</h1>
        <p>Choose an available title from the library to start watching.</p>
        <Link to="/browse">Back to Browse</Link>
      </section>
    );
  }

  const metadata = [
    movie.year && { label: 'Year', value: movie.year },
    movie.rating !== null && { label: 'Rating', value: `${movie.rating.toFixed(1)} / 10` },
    movie.source && { label: 'Source', value: movie.source },
    movie.size && { label: 'Size', value: movie.size },
    movie.seeders !== null && { label: 'Seeders', value: String(movie.seeders) },
    movie.leechers !== null && { label: 'Leechers', value: String(movie.leechers) },
    durationLabel(videoDuration) && { label: 'Duration', value: durationLabel(videoDuration) },
  ].filter(Boolean) as Array<{ label: string; value: string }>;

  const heroDetails = [
    movie.year,
    movie.rating !== null ? `★ ${movie.rating.toFixed(1)}` : null,
    durationLabel(videoDuration),
  ].filter(Boolean) as string[];
  const hasStreamDetails = Boolean(movie.source || movie.size || movie.seeders !== null || movie.leechers !== null);

  return (
    <section className="watch-page">
      <header className="watch-hero">
        {movie.posterUrl && <div className="watch-hero__art" style={{ backgroundImage: `url(${movie.posterUrl})` }} aria-hidden="true" />}
        <div className="watch-hero__content">
          <Link className="watch-back" to="/browse">← Back to Browse</Link>
          <div className="watch-title-row">
            {movie.posterUrl && <img className="watch-title-row__poster" src={movie.posterUrl} alt="" />}
            <div>
              <span className="watch-movie-info__eyebrow">Now streaming</span>
              <h1>{movie.title}</h1>
              {heroDetails.length > 0 && <div className="watch-hero__details">{heroDetails.map((detail) => <span key={detail}>{detail}</span>)}</div>}
            </div>
          </div>
          <button className="watch-primary-action" type="button" onClick={attemptPlayback} disabled={!jobId || streamState === 'starting' || streamState === 'waiting'}>
            <span aria-hidden="true">▶</span>
            {streamState === 'playing' ? 'Playing now' : streamState === 'ready' ? 'Start watching' : 'Preparing stream'}
          </button>
          <SaveMovieButton key={movie.tmdbId ?? movie.id} movie={movie} />
        </div>
      </header>

      <div className="watch-layout">
        <main className="watch-main">
          <div className={`watch-player-shell watch-player-shell--${streamState}`}>
            {movie.posterUrl && <div className="watch-player-shell__backdrop" style={{ backgroundImage: `url(${movie.posterUrl})` }} aria-hidden="true" />}
            {jobId && streamState !== 'error' && (
              <video
                ref={videoRef}
                className="watch-player"
                controls
                autoPlay
                preload="auto"
                poster={movie.posterUrl ?? undefined}
                src={streamUrl(jobId)}
                onLoadedMetadata={onLoadedMetadata}
                onCanPlay={attemptPlayback}
                onTimeUpdate={onTimeUpdate}
                onPlaying={() => setStreamState('playing')}
                onEnded={() => void persistProgress(true)}
                onError={() => {
                  setStreamState('error');
                  setStreamError('The stream could not be played. Please try again later.');
                }}
              />
            )}
            {playerTitle && (
              <div className="watch-player-status">
                <span className="watch-player-status__spinner" />
                <div className="watch-player-status__copy">
                  <span>Stream preparation</span>
                  <strong>{playerTitle}</strong>
                  <p>{streamState === 'waiting' ? 'We start playback only after there is a safe buffer, so the video does not fail or stop immediately.' : 'Press play to begin watching.'}</p>
                  <div className="watch-player-status__steps"><span className="watch-player-status__step watch-player-status__step--complete">Movie found</span><span className={`watch-player-status__step ${streamState === 'ready' ? 'watch-player-status__step--complete' : ''}`}>{streamState === 'ready' ? 'Ready to play' : 'Building buffer'}</span></div>
                  {streamState === 'ready' && <button type="button" onClick={attemptPlayback}>Start playback</button>}
                </div>
              </div>
            )}
            {streamState === 'error' && <div className="watch-player-status watch-player-status--error"><strong>{streamError}</strong><Link to="/browse">Choose another movie</Link></div>}
          </div>

          {movie.summary && <section className="watch-overview"><div className="watch-overview__heading"><span>Overview</span></div><p>{movie.summary}</p></section>}
          <CommentsSection movieId={socialMovieId} viewer={profile ? { id: profile.id, username: profile.username } : null} />
        </main>

        <aside className="watch-sidebar">
          {metadata.length > 0 && <section className="watch-info-card"><h2>Movie info</h2><dl>{metadata.map((item) => <div key={item.label}><dt>{item.label}</dt><dd>{item.value}</dd></div>)}</dl></section>}
          {hasStreamDetails && <section className="watch-info-card"><h2>Stream source</h2><dl>
            {movie.source && <div><dt>Source</dt><dd>{movie.source}</dd></div>}
            {movie.size && <div><dt>Size</dt><dd>{movie.size}</dd></div>}
            {movie.seeders !== null && <div><dt>Seeders</dt><dd>{movie.seeders}</dd></div>}
            {movie.leechers !== null && <div><dt>Peers</dt><dd>{movie.leechers}</dd></div>}
          </dl><p className={streamState === 'playing' ? 'watch-stream-status watch-stream-status--live' : 'watch-stream-status'}>{streamState === 'playing' ? 'Live stream active' : streamState === 'waiting' ? `Preparing ${bufferProgress}%` : 'Stream preparing'}</p></section>}
        </aside>
      </div>
    </section>
  );
}
