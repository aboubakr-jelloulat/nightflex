import { useEffect, useRef, useState, type SyntheticEvent } from 'react';
import { Link, useLocation, useParams } from 'react-router-dom';
import { useAuth } from '../../../hooks/auth/useAuth';
import { authorizeStreamWorker, setStreamAccessToken } from '../../../lib/client';
import { getProfile, type Profile } from '../../profile/api';
import type { BrowseMovie } from '../../browse/api';
import { getMovieDetails, getSavedMovies, removeSavedMovie, saveMovie } from '../../browse/api';
import { CommentsSection } from '../components/CommentsSection';
import {
  createWatchHistory,
  getExistingWatchHistory,
  startStreaming,
  streamUrl,
  subtitleUrl,
  type WatchHistoryEntry,
  updateWatchHistory,
  waitForStreamingAuthorization,
} from '../api';
import '../watch.css';

interface LocationState {
  movie?: BrowseMovie;
}

type StreamState = 'starting' | 'waiting' | 'ready' | 'playing' | 'error';

function readSavedMovie(movieId: string | undefined): BrowseMovie | null {
  if (!movieId) return null;
  try {
    const item = sessionStorage.getItem(`nightflex:watch-movie:${movieId}`);
    return item ? JSON.parse(item) as BrowseMovie : null;
  } catch {
    return null;
  }
}

function saveMovieForWatch(movieId: string, movie: BrowseMovie): void {
  try {
    sessionStorage.setItem(`nightflex:watch-movie:${movieId}`, JSON.stringify(movie));
  } catch {
    // Session storage is only a refresh optimization, so quota/privacy failures are safe to ignore.
  }
}

function durationLabel(seconds: number | null): string | null {
  if (!seconds || !Number.isFinite(seconds)) return null;
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  return hours ? `${hours}h ${minutes}m` : `${minutes}m`;
}

function SaveMovieButton({ movie }: { movie: BrowseMovie }) {
  const { isAuthenticated } = useAuth();
  const [savedId, setSavedId] = useState<string | null>(null);
  const [isSaving, setIsSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    if (!isAuthenticated) return;
    void getSavedMovies().then((saved) => {
      const item = saved.find((candidate) => candidate.tmdbId === movie.tmdbId);
      if (!cancelled) setSavedId(item?.savedMovieId ?? null);
    }).catch(() => { if (!cancelled) setError('Saved titles are unavailable right now.'); });
    return () => { cancelled = true; };
  }, [isAuthenticated, movie.tmdbId]);

  // History controls let an authenticated viewer save or remove this movie from their library.
  const handleSave = async () => {
    if (!isAuthenticated) { setError('Sign in to save titles.'); return; }
    setIsSaving(true); setError(null);
    try {
      if (savedId) { await removeSavedMovie(savedId); setSavedId(null); }
      else { await saveMovie(movie); const saved = await getSavedMovies(); setSavedId(saved.find((item) => item.tmdbId === movie.tmdbId)?.savedMovieId ?? null); }
    } catch { setError('Your saved titles could not be updated. Please try again.'); }
    finally { setIsSaving(false); }
  };

  return (
    <div>
      <button className="watch-save-action" type="button" onClick={() => void handleSave()} disabled={isSaving} aria-pressed={Boolean(savedId)}>
        <svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">
          <path d="M6.5 4.75A1.75 1.75 0 0 1 8.25 3h7.5a1.75 1.75 0 0 1 1.75 1.75v15.07a.75.75 0 0 1-1.19.61L12 17.2l-4.31 3.23a.75.75 0 0 1-1.19-.6V4.75Z" />
        </svg>
        {isSaving ? 'Saving...' : savedId ? 'Saved' : 'Save'}
      </button>
      {error && <p className="watch-save-error" role="alert">{error}</p>}
    </div>
  );
}

export function Watch() {
  const { movieId } = useParams();
  const location = useLocation();
  const { accessToken, isAuthenticated } = useAuth();
  const videoRef = useRef<HTMLVideoElement>(null);
  const startKeyRef = useRef<string | null>(null);
  const isPersistingProgressRef = useRef(false);
  const resumeAppliedForHistoryRef = useRef<string | null>(null);
  const [jobId, setJobId] = useState<string | null>(null);
  const [streamState, setStreamState] = useState<StreamState>('starting');
  const [streamError, setStreamError] = useState<string | null>(null);
  const [bufferProgress, setBufferProgress] = useState(0);
  const [profile, setProfile] = useState<Profile | null>(null);
  const [history, setHistory] = useState<WatchHistoryEntry | null>(null);
  const [videoDuration, setVideoDuration] = useState<number | null>(null);
  const [streamRequestAttempt, setStreamRequestAttempt] = useState(0);
  const [movie, setMovie] = useState<BrowseMovie | null>(() => {
    const fromState = (location.state as LocationState | null)?.movie;
    return fromState ?? readSavedMovie(movieId);
  });
  const [isHydratingMovie, setIsHydratingMovie] = useState(false);

  // Hydration uses router state first, session storage after refresh, then the movie API for direct links.
  useEffect(() => {
    const fromState = (location.state as LocationState | null)?.movie;
    const fromSession = readSavedMovie(movieId);
    if (fromState) {
      setMovie(fromState);
      setIsHydratingMovie(false);
      return undefined;
    }
    if (fromSession) {
      setMovie(fromSession);
      setIsHydratingMovie(false);
      return undefined;
    }
    if (!movieId) {
      setMovie(null);
      setIsHydratingMovie(false);
      return undefined;
    }

    let cancelled = false;
    setMovie(null);
    setIsHydratingMovie(true);
    void getMovieDetails(movieId).then((details) => {
      if (cancelled) return;
      setMovie(details);
      saveMovieForWatch(movieId, details);
    }).catch(() => {
      if (!cancelled) setMovie(null);
    }).finally(() => {
      if (!cancelled) setIsHydratingMovie(false);
    });
    return () => { cancelled = true; };
  }, [location.state, movieId]);

  const tmdbId = Number(movie?.tmdbId ?? movie?.id);
  const validTmdbId = Number.isSafeInteger(tmdbId) && tmdbId > 0 ? tmdbId : null;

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
    if (!isAuthenticated || !validTmdbId) {
      setHistory(null);
      return () => { cancelled = true; };
    }
    void getExistingWatchHistory(validTmdbId).then((entry) => {
      if (!cancelled) setHistory(entry);
    }).catch(() => {
      if (!cancelled) setHistory(null);
    });
    return () => { cancelled = true; };
  }, [isAuthenticated, validTmdbId]);

  useEffect(() => {
    resumeAppliedForHistoryRef.current = null;
    return undefined;
  }, [validTmdbId]);

  // Streaming starts only after hydration supplies a playable movie and has a five-second authorization deadline.
  useEffect(() => {
    if (!movie) {
      startKeyRef.current = null;
      setJobId(null);
      setStreamState('error');
      setStreamError('Movie details are unavailable. Return to Browse and select a title to watch.');
      return;
    }
    if (!movie.tmdbId || (!movie.magnet && !movie.torrentUrl)) {
      startKeyRef.current = null;
      setJobId(null);
      setStreamState('error');
      setStreamError(`No torrent is available for “${movie.title}” yet.`);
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
    let authorizationFinished = false;
    let authorizationTimedOut = false;
    const authorizationTimeout = window.setTimeout(() => {
      if (!cancelled && !authorizationFinished) {
        authorizationTimedOut = true;
        setStreamState('error');
        setStreamError('Secure stream authorization timed out after 5s. Please try again.');
      }
    }, 5_000);

    void startStreaming(movie).then(async (job) => {
      setStreamAccessToken(accessToken);
      await waitForStreamingAuthorization();
      await authorizeStreamWorker();
      if (cancelled || authorizationTimedOut) return;
      authorizationFinished = true;
      window.clearTimeout(authorizationTimeout);
      setJobId(job.job_id);
      setStreamState('waiting');
    }).catch((error: unknown) => {
      if (!cancelled && !authorizationTimedOut) {
        window.clearTimeout(authorizationTimeout);
        setStreamState('error');
        setStreamError(error instanceof Error && error.message.startsWith('STREAM_AUTH_')
          ? 'Secure stream authorization is not ready. Refresh the page and try again.'
          : 'We couldn’t prepare this movie. Please try another available title.');
      }
    });

    return () => {
      cancelled = true;
      window.clearTimeout(authorizationTimeout);
      // Allow the next effect run to finish setup after a token change or Strict Mode cleanup.
      if (startKeyRef.current === streamKey) startKeyRef.current = null;
    };
  }, [accessToken, movie, streamRequestAttempt]);

  // Resume playback once both the browser duration and the user's saved history are available.
  const resumeFromHistory = (video: HTMLVideoElement) => {
    if (!history || history.completed || resumeAppliedForHistoryRef.current === history.id || !Number.isFinite(video.duration) || video.duration <= 0) return;
    const resumeAt = Math.min(Math.max(0, history.progress_seconds), Math.max(0, video.duration - 1));
    if (resumeAt > 0) video.currentTime = resumeAt;
    resumeAppliedForHistoryRef.current = history.id;
  };

  useEffect(() => {
    if (videoRef.current) resumeFromHistory(videoRef.current);
  }, [history, videoDuration]);

  // Save progress only when playback pauses or ends, creating the history row when needed.
  const persistProgress = async (completed: boolean) => {
    const video = videoRef.current;
    if (!video || !isAuthenticated || !validTmdbId || !movie || !Number.isFinite(video.duration) || video.duration <= 0) return;
    if (isPersistingProgressRef.current) return;
    isPersistingProgressRef.current = true;
    const progressSeconds = Math.max(0, Math.floor(video.currentTime));
    const durationSeconds = Math.max(1, Math.floor(video.duration));
    try {
      if (history) {
        const updated = await updateWatchHistory(history.id, { progressSeconds, completed });
        setHistory(updated);
      } else {
        const created = await createWatchHistory({
          tmdbId: validTmdbId,
          movieTitle: movie.title,
          posterPath: movie.posterUrl,
          magnet: movie.magnet,
          torrentUrl: movie.torrentUrl,
          progressSeconds,
          durationSeconds,
          completed,
        });
        setHistory(created);
      }
    } catch {
      // Progress persistence is non-blocking: playback should never be interrupted.
    } finally {
      isPersistingProgressRef.current = false;
    }
  };

  const onLoadedMetadata = (event: SyntheticEvent<HTMLVideoElement>) => {
    setVideoDuration(event.currentTarget.duration);
    resumeFromHistory(event.currentTarget);
  };

  // Send the final playback position during page exit when normal async requests may be cancelled.
  useEffect(() => {
    const sendProgressBeacon = () => {
      const video = videoRef.current;
      if (!video || !validTmdbId || !Number.isFinite(video.duration) || video.duration <= 0) return;
      navigator.sendBeacon('/api/v1/watch-history/beacon', JSON.stringify({
        tmdbId: validTmdbId,
        progress: Math.max(0, Math.floor(video.currentTime)),
        duration: Math.max(1, Math.floor(video.duration)),
      }));
    };
    const handleVisibilityChange = () => {
      if (document.visibilityState === 'hidden') sendProgressBeacon();
    };
    window.addEventListener('beforeunload', sendProgressBeacon);
    document.addEventListener('visibilitychange', handleVisibilityChange);
    return () => {
      window.removeEventListener('beforeunload', sendProgressBeacon);
      document.removeEventListener('visibilitychange', handleVisibilityChange);
    };
  }, [validTmdbId]);

  const attemptPlayback = () => {
    const video = videoRef.current;
    if (!video) return;
    void video.play()
      .then(() => setStreamState('playing'))
      .catch(() => setStreamState('ready'));
  };

  const retryStream = () => {
    startKeyRef.current = null;
    setJobId(null);
    setBufferProgress(0);
    setStreamError(null);
    setStreamState('starting');
    setStreamRequestAttempt((attempt) => attempt + 1);
  };

  const handleVideoError = () => {
    setStreamState('error');
    setStreamError('The stream could not be played. Please try another movie.');
  };

  const isBuffering = streamState === 'starting' || streamState === 'waiting';
  const shouldMountVideo = Boolean(jobId) && streamState !== 'error';

  if (isHydratingMovie) {
    return (
      <section className="watch-page watch-page--missing">
        <p>Loading movie...</p>
      </section>
    );
  }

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
    durationLabel(videoDuration) && { label: 'Duration', value: durationLabel(videoDuration) },
    movie.genre && { label: 'Genre', value: movie.genre },
  ].filter(Boolean) as Array<{ label: string; value: string }>;

  const heroDetails = [
    movie.year,
    movie.rating !== null ? `★ ${movie.rating.toFixed(1)}` : null,
    durationLabel(videoDuration),
  ].filter(Boolean) as string[];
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
          <div className="watch-hero-actions">
            <button className="watch-primary-action" type="button" onClick={attemptPlayback} disabled={!jobId || streamState === 'starting' || streamState === 'waiting'}>
              <span aria-hidden="true">▶</span>
              {streamState === 'playing' ? 'Playing now' : streamState === 'ready' ? 'Start watching' : 'Getting ready'}
            </button>
            <SaveMovieButton key={movie.tmdbId ?? movie.id} movie={movie} />
          </div>
        </div>
      </header>

      <div className="watch-layout">
        <main className="watch-main">
          <div className={`watch-player-shell watch-player-shell--${streamState}`}>
            {movie.posterUrl && <div className="watch-player-shell__backdrop" style={{ backgroundImage: `url(${movie.posterUrl})` }} aria-hidden="true" />}
            {jobId && shouldMountVideo && (
              <video
                key={jobId}
                ref={videoRef}
                className="watch-player"
                controls
                autoPlay
                preload="auto"
                poster={movie.posterUrl ?? undefined}
                src={streamUrl(jobId)}
                onLoadedMetadata={onLoadedMetadata}
                onCanPlay={attemptPlayback}
                onPause={() => void persistProgress(false)}
                onWaiting={() => setStreamState('waiting')}
                onPlaying={() => setStreamState('playing')}
                onEnded={() => void persistProgress(true)}
                onError={handleVideoError}
              >
                <track kind="subtitles" src={subtitleUrl(jobId)} srcLang="en" label="English" default />
              </video>
            )}
            {isBuffering && (
              <div className="watch-buffer-status">
                <div><span>Buffering stream</span><strong>{bufferProgress.toFixed(bufferProgress < 10 ? 1 : 0)}%</strong></div>
                <div className="watch-buffer-status__track" role="progressbar" aria-label="Buffering stream" aria-valuemin={0} aria-valuemax={100} aria-valuenow={bufferProgress}><span style={{ width: `${bufferProgress}%` }} /></div>
              </div>
            )}
            {streamState === 'error' && <div className="watch-player-error"><span aria-hidden="true">!</span><div><strong>Playback is unavailable</strong><p>{streamError ?? 'This stream could not be started right now.'}</p><div className="watch-player-error__actions"><button type="button" onClick={retryStream}>Try again</button><Link to="/browse">Back to Browse</Link></div></div></div>}
          </div>

          {movie.summary && <section className="watch-overview"><div className="watch-overview__heading"><span>Overview</span></div><p>{movie.summary}</p></section>}
          <CommentsSection tmdbId={validTmdbId} viewer={profile ? { id: profile.id, username: profile.username } : null} />
        </main>

        <aside className="watch-sidebar">
          {metadata.length > 0 && <section className="watch-info-card"><h2>Movie info</h2><dl>{metadata.map((item) => <div key={item.label}><dt>{item.label}</dt><dd>{item.value}</dd></div>)}</dl></section>}
          <section className="watch-info-card watch-stream-info"><h2>Stream Source</h2><dl>
            <div><dt>Seeds</dt><dd>{movie.seeders?.toLocaleString() ?? '—'}</dd></div>
            <div><dt>Peers</dt><dd>{movie.leechers?.toLocaleString() ?? '—'}</dd></div>
          </dl><p className={streamState === 'playing' || streamState === 'ready' ? 'watch-stream-info__status watch-stream-info__status--live' : 'watch-stream-info__status'}>{streamState === 'playing' || streamState === 'ready' ? 'Live stream active' : 'Connecting stream'}</p></section>
        </aside>
      </div>
    </section>
  );
}
