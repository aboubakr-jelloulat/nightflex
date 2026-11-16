import { useCallback, useEffect, useMemo, useRef, useState, type SyntheticEvent } from 'react';
import { Link, useLocation, useParams } from 'react-router-dom';
import { useAuth } from '../../../hooks/auth/useAuth';
import { createStreamSession } from '../../auth/api';
import { getProfile, type Profile } from '../../profile/api';
import type { BrowseMovie } from '../../browse/api';
import { getSavedMovies, removeSavedMovie, saveMovie } from '../../browse/api';
import { CommentsSection } from '../components/CommentsSection';
import { AlertIcon, ArrowLeftIcon, BookmarkIcon, PlayIcon } from '../components/WatchIcons';
import {
  createWatchHistory,
  getExistingWatchHistory,
  getStreamJobStatus,
  startStreaming,
  streamUrl,
  subtitleUrl,
  type WatchHistoryEntry,
  updateWatchHistory,
} from '../api';
import '../watch.css';

interface LocationState {
  movie?: BrowseMovie;
  jobId?: string;
}

type StreamState = 'starting' | 'waiting' | 'ready' | 'playing' | 'error';
const MAX_MEDIA_RECOVERY_ATTEMPTS = 1;
const STREAM_PREPARATION_TIMEOUT_MS = 5 * 60 * 1000;
const STREAM_STATUS_REQUEST_TIMEOUT_MS = 30 * 1000;
const STREAM_SESSION_RENEWAL_MS = 150 * 60 * 1000;
const STREAM_SESSION_RETRY_MS = 60 * 1000;
const PROGRESS_CHECKPOINT_SECONDS = 30;

function BufferingSpinner() {
  return (
    <span className="watch-buffer-spinner" aria-hidden="true" />
  );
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
        <BookmarkIcon className="h-4 w-4" />
        {isSaving ? 'Saving...' : savedId ? 'Saved' : 'Save'}
      </button>
      {error && <p className="watch-save-error" role="alert">{error}</p>}
    </div>
  );
}

export function Watch() {
  const { movieId } = useParams();
  const location = useLocation();
  const { isAuthenticated } = useAuth(); // context = context is used to get the access token in the top level
  const videoRef = useRef<HTMLVideoElement>(null);
  const retryButtonRef = useRef<HTMLButtonElement>(null);
  const startKeyRef = useRef<string | null>(null);
  const streamReadyRef = useRef(false);
  const isPersistingProgressRef = useRef(false);
  const resumeAppliedForHistoryRef = useRef<string | null>(null);
  const hasPlaybackStartedRef = useRef(false);
  const mediaRecoveryAttemptsRef = useRef(0);
  const mediaRecoveryPositionRef = useRef<number | null>(null);
  const lastProgressCheckpointRef = useRef(0);
  const persistProgressRef = useRef<(completed: boolean, keepalive?: boolean) => Promise<void>>(async () => undefined);
  const [jobId, setJobId] = useState<string | null>(null);
  const [streamState, setStreamState] = useState<StreamState>('starting');
  const [streamError, setStreamError] = useState<string | null>(null);
  const [profile, setProfile] = useState<Profile | null>(null);
  const [history, setHistory] = useState<WatchHistoryEntry | null>(null);
  const [videoDuration, setVideoDuration] = useState<number | null>(null);
  const [streamRequestAttempt, setStreamRequestAttempt] = useState(0);
  const [mediaRequestAttempt, setMediaRequestAttempt] = useState(0);
  const [hasEnglishSubtitle, setHasEnglishSubtitle] = useState(false);
  const [isReconnecting, setIsReconnecting] = useState(false);

  const movie = useMemo(() => {
    const fromState = (location.state as LocationState | null)?.movie;
    return fromState ?? readSavedMovie(movieId);
  }, [location.state, movieId]);
  const initialJobId = typeof (location.state as LocationState | null)?.jobId === 'string'
    ? (location.state as LocationState).jobId
    : null;
  const movieTitle = movie?.title;
  const tmdbId = Number(movie?.tmdbId ?? movie?.id);
  const validTmdbId = Number.isSafeInteger(tmdbId) && tmdbId > 0 ? tmdbId : null;

  useEffect(() => {
    document.title = movieTitle ? `${movieTitle} | Nightflex` : 'Watch | Nightflex';
  }, [movieTitle]);

  useEffect(() => {
    if (streamState !== 'error') return;
    const frame = window.requestAnimationFrame(() => retryButtonRef.current?.focus());
    return () => window.cancelAnimationFrame(frame);
  }, [streamState]);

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
    hasPlaybackStartedRef.current = false;
    mediaRecoveryAttemptsRef.current = 0;
    mediaRecoveryPositionRef.current = null;
    lastProgressCheckpointRef.current = 0;
    return undefined;
  }, [validTmdbId]);

  useEffect(() => {
    if (!movie) {
      startKeyRef.current = null;
      setJobId(null);
      setStreamState('error');
      setStreamError('Movie details are unavailable. Return to Browse and select a title to watch.');
      return;
    }
    if (!movie.tmdbId) {
      startKeyRef.current = null;
      setJobId(null);
      setStreamState('error');
      setStreamError(`Movie details are unavailable for “${movie.title}”.`);
      return;
    }

    const streamKey = movie.tmdbId;
    if (startKeyRef.current === streamKey) return;
    startKeyRef.current = streamKey;
    let cancelled = false;
    let statusRequest: AbortController | undefined;
    streamReadyRef.current = false;
    setJobId(null);
    setHasEnglishSubtitle(false);
    setStreamState('starting');
    setStreamError(null);
    const preparationDeadline = Date.now() + STREAM_PREPARATION_TIMEOUT_MS;

    // Browse/Search already start the job to check availability before navigation.
    void (initialJobId && streamRequestAttempt === 0
      ? Promise.resolve({ job_id: initialJobId })
      : startStreaming(movie)).then(async (job) => {
      if (!job.job_id) throw new Error('TORRENT_UNAVAILABLE');
      if (cancelled) return;
      setStreamState('waiting'); 
      while (!cancelled) {
        const remaining = preparationDeadline - Date.now();
        if (remaining <= 0) throw new Error('STREAM_PREPARATION_TIMEOUT');
        statusRequest = new AbortController();
        const timer = window.setTimeout(
          () => statusRequest?.abort(),
          Math.min(STREAM_STATUS_REQUEST_TIMEOUT_MS, remaining),
        );
        let status;
        try {
          status = await getStreamJobStatus(job.job_id, statusRequest.signal);
        } catch (error) {
          if (statusRequest.signal.aborted && !cancelled) continue;
          throw error;
        } finally {
          window.clearTimeout(timer);
          statusRequest = undefined;
        }
        if (cancelled) return;
        if (status.status === 'failed') throw new Error(status.error ?? 'Download failed');
        if (status.streamable) {
          setHasEnglishSubtitle(status.has_english_subtitle);
          break;
        }
        const wait = preparationDeadline - Date.now();
        if (wait <= 0) throw new Error('STREAM_PREPARATION_TIMEOUT');
        await new Promise((resolve) => window.setTimeout(resolve, Math.min(3000, wait)));
      }
      if (cancelled) return;
      await createStreamSession();
      if (cancelled) return;
      streamReadyRef.current = true;
      setJobId(job.job_id);
    }).catch((error: unknown) => {
      if (!cancelled && !streamReadyRef.current) {
        setStreamState('error');
        setStreamError(error instanceof Error && error.message === 'TORRENT_UNAVAILABLE'
          ? `No torrent is available for “${movie.title}” right now.`
          : error instanceof Error && error.message === 'STREAM_PREPARATION_TIMEOUT'
          ? 'This stream took too long to prepare. Please try again later.'
          : error instanceof Error && error.message.startsWith('STREAM_AUTH_')
          ? 'Secure stream authorization is not ready. Refresh the page and try again.'
          : 'We couldn’t prepare this movie. Please try another available title.');
      }
    });

    return () => {
      cancelled = true;
      statusRequest?.abort();
      // Allow the next retry or Strict Mode effect run to finish setup.
      if (startKeyRef.current === streamKey) startKeyRef.current = null;
    };
  }, [initialJobId, movie, streamRequestAttempt]);

  useEffect(() => {
    if (!jobId) return;

    let cancelled = false;
    let timer: number;
    const renewStreamSession = (delay: number) => {
      timer = window.setTimeout(() => {
        void createStreamSession()
          .then(() => {
            if (!cancelled) renewStreamSession(STREAM_SESSION_RENEWAL_MS);
          })
          .catch(() => {
            if (!cancelled) renewStreamSession(STREAM_SESSION_RETRY_MS);
          });
      }, delay);
    };

    renewStreamSession(STREAM_SESSION_RENEWAL_MS);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [jobId]);

  useEffect(() => {
    const video = videoRef.current;
    if (!video) return;

    return () => {
      video.pause();
      video.removeAttribute('src');
      video.load();
      if ('mediaSession' in navigator) {
        navigator.mediaSession.metadata = null;
        navigator.mediaSession.playbackState = 'none';
      }
    };
  }, [jobId, mediaRequestAttempt]);

  // Resume playback from the last watched position 
  const resumeFromHistory = (video: HTMLVideoElement) => {
    if (!history || history.completed || resumeAppliedForHistoryRef.current === history.id || !Number.isFinite(video.duration) || video.duration <= 0) return;
    const resumeAt = Math.min(Math.max(0, history.progress_seconds), Math.max(0, video.duration - 1));
    if (resumeAt > 0) video.currentTime = resumeAt;
    resumeAppliedForHistoryRef.current = history.id;
  };

  useEffect(() => {
    if (videoRef.current) resumeFromHistory(videoRef.current);
  }, [history, videoDuration]);

  // persistProgress = save current progress of movie , called when user leaves the page or video is paused or ended
  const persistProgress = useCallback(async (completed: boolean, keepalive = false) => {
    const video = videoRef.current;
    if (!video || !isAuthenticated || !validTmdbId || !movie || !Number.isFinite(video.duration) || video.duration <= 0) return;
    if (isPersistingProgressRef.current) return;
    isPersistingProgressRef.current = true;
    const durationSeconds = Math.max(1, Math.floor(video.duration));
    const progressSeconds = Math.min(
      Math.max(0, Math.floor(video.currentTime)),
      history?.movie_duration_seconds ?? durationSeconds,
    );
    try {
      if (history) { // if there is an existing history entry, update it
        const updated = await updateWatchHistory(history.id, { progressSeconds, completed }, keepalive);
        setHistory(updated);
      } else { // create a new one
        const created = await createWatchHistory({
          tmdbId: validTmdbId,
          movieTitle: movie.title,
          posterPath: movie.posterUrl,
          magnet: movie.magnet,
          torrentUrl: movie.torrentUrl,
          progressSeconds,
          durationSeconds,
          completed,
        }, keepalive);
        setHistory(created);
      }
    } catch {
      // Progress persistence is non-blocking: playback should never be interrupted.
    } finally {
      isPersistingProgressRef.current = false;
    }
  }, [history, isAuthenticated, movie, validTmdbId]);

  useEffect(() => {
    persistProgressRef.current = persistProgress;
  }, [persistProgress]);

  useEffect(() => {
    const saveProgressWhenLeaving = () => {
      if (hasPlaybackStartedRef.current) void persistProgressRef.current(false, true);
    };

    window.addEventListener('pagehide', saveProgressWhenLeaving);
    return () => {
      window.removeEventListener('pagehide', saveProgressWhenLeaving);
      saveProgressWhenLeaving();
    };
  }, []);

  const onLoadedMetadata = (event: SyntheticEvent<HTMLVideoElement>) => {
    setVideoDuration(event.currentTarget.duration);
    const recoveryPosition = mediaRecoveryPositionRef.current;
    if (recoveryPosition !== null && Number.isFinite(event.currentTarget.duration) && event.currentTarget.duration > 0) {
      event.currentTarget.currentTime = Math.min(recoveryPosition, Math.max(0, event.currentTarget.duration - 1));
      mediaRecoveryPositionRef.current = null;
      return;
    }
    resumeFromHistory(event.currentTarget);
    void persistProgress(false, true);
  };

  const checkpointProgress = (event: SyntheticEvent<HTMLVideoElement>) => {
    const progressSeconds = Math.floor(event.currentTarget.currentTime);
    if (progressSeconds - lastProgressCheckpointRef.current < PROGRESS_CHECKPOINT_SECONDS) return;
    lastProgressCheckpointRef.current = progressSeconds;
    void persistProgress(false);
  };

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
    setStreamError(null);
    setStreamState('starting');
    setStreamRequestAttempt((attempt) => attempt + 1);
  };

  const handleVideoError = (event: SyntheticEvent<HTMLVideoElement>) => {
    // MEDIA_ERR_NETWORK covers every media network failure, not just a 401.
    // Retry the media element once, on the same job and at the same position;
    // never create a second torrent job for a temporary interruption.
    const video = event.currentTarget;
    if (navigator.onLine && video.error?.code === 2
        && mediaRecoveryAttemptsRef.current < MAX_MEDIA_RECOVERY_ATTEMPTS) {
      mediaRecoveryAttemptsRef.current += 1;
      mediaRecoveryPositionRef.current = Number.isFinite(video.currentTime) ? video.currentTime : null;
      setIsReconnecting(true);
      setStreamState('waiting');
      void createStreamSession()
        .then(() => setMediaRequestAttempt((attempt) => attempt + 1))
        .catch(() => {
          setIsReconnecting(false);
          setStreamState('error');
          setStreamError('Secure stream authorization could not be renewed. Please try again.');
        });
      return;
    }
    setStreamState('error');
    setStreamError(navigator.onLine
      ? 'Playback could not reconnect. Please try again.'
      : 'You appear to be offline. Check your connection and try again.');
  };

  const isBuffering = streamState === 'starting' || streamState === 'waiting';
  const showReconnecting = Boolean(jobId) && isReconnecting && streamState === 'waiting';
  const shouldMountVideo = Boolean(jobId) && streamState !== 'error';

  if (!movie) {
    return (
      <section className="watch-page watch-page--missing">
        <h1>Movie not selected</h1>
        <p>Choose an available title from the library to start watching.</p>
        <Link to="/browse">Back to Browse</Link>
      </section>
    );
  }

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
          <Link className="watch-back" to="/browse"><ArrowLeftIcon className="h-4 w-4" />Back to Browse</Link>
          <div className="watch-title-row">
            {movie.posterUrl && <img className="watch-title-row__poster" src={movie.posterUrl} alt="" />}
            <div>
              <span className="watch-movie-info__eyebrow">Now streaming</span>
              <h1 className="wrap-anywhere">{movie.title}</h1>
              {heroDetails.length > 0 && <div className="watch-hero__details">{heroDetails.map((detail, index) => <span key={`${detail}-${index}`}>{detail}</span>)}</div>}
            </div>
          </div>
          <div className="watch-hero-actions">
            <button className="watch-primary-action" type="button" onClick={attemptPlayback} disabled={!jobId || streamState === 'starting' || streamState === 'waiting'}>
              <PlayIcon className="h-4 w-4" />
              {streamState === 'playing' ? 'Playing now' : streamState === 'ready' ? 'Start watching' : 'Getting ready'}
            </button>
            <SaveMovieButton key={movie.tmdbId ?? movie.id} movie={movie} />
          </div>
        </div>
      </header>

      <div className="watch-layout">
        <section className="watch-main" aria-label={`${movie.title} playback`}>
          <div className={`watch-player-shell watch-player-shell--${streamState}`}>
            {movie.posterUrl && <div className="watch-player-shell__backdrop" style={{ backgroundImage: `url(${movie.posterUrl})` }} aria-hidden="true" />}
            {jobId && shouldMountVideo && (
              <video
                key={`${jobId}:${mediaRequestAttempt}`}
                ref={videoRef}
                className="watch-player"
                aria-label={`${movie.title} video player`}
                controls
                autoPlay
                preload="auto"
                poster={movie.posterUrl ?? undefined}
                src={streamUrl(jobId)} // *****   start streaming Set the video source
                onLoadedMetadata={onLoadedMetadata}
                onCanPlay={attemptPlayback}
                onTimeUpdate={checkpointProgress}
                onPause={() => void persistProgress(false, true)} // persist progress when the video is paused
                onWaiting={(event) => {
                  setIsReconnecting(event.currentTarget.currentTime > 0);
                  setStreamState('waiting');
                }}
                onStalled={(event) => {
                  setIsReconnecting(event.currentTarget.currentTime > 0);
                  setStreamState('waiting');
                }}
                onPlaying={() => {
                  hasPlaybackStartedRef.current = true;
                  setIsReconnecting(false);
                  setStreamState('playing');
                  // Keep the first history write alive if the user navigates away
                  // immediately after playback starts.
                  void persistProgress(false, true);
                }}
                onEnded={() => void persistProgress(true)} // persist progress when the video ends and mark it as completed
                onError={handleVideoError}
              >
                {hasEnglishSubtitle && <track kind="subtitles" src={subtitleUrl(jobId)} srcLang="en" label="English" default />}
              </video>
            )}
            {isBuffering && (
              <div className="watch-buffer-status" role="status" aria-live="polite">
                <BufferingSpinner />
                <div>
                  <strong>{showReconnecting ? 'Reconnecting to stream' : 'Buffering stream'}</strong>
                  <span>{showReconnecting ? 'Trying to restore playback…' : 'Your movie will start when enough data is ready.'}</span>
                </div>
              </div>
            )}
            {streamState === 'error' && <div className="watch-player-error" role="alert"><AlertIcon className="watch-error-icon" /><div><strong>Playback is unavailable</strong><p>{streamError ?? 'This stream could not be started right now.'}</p><div className="watch-player-error__actions"><button ref={retryButtonRef} type="button" onClick={() => retryStream()}>Try again</button><Link to="/browse">Back to Browse</Link></div></div></div>}
          </div>

          {movie.summary && <section className="watch-overview" aria-labelledby="overview-heading"><h2 id="overview-heading" className="watch-overview__heading">Overview</h2><p>{movie.summary}</p></section>}
          <CommentsSection tmdbId={validTmdbId} viewer={profile ? { id: profile.id, username: profile.username } : null} />
        </section>

      </div>
    </section>
  );
}
