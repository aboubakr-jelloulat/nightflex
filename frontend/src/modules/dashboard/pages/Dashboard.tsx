import { useEffect, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useAuth } from '../../../hooks/auth/useAuth';
import { NoTorrentDialog } from '../../../components/NoTorrentDialog';
import { getPopularMovies, getTopRatedMovies, getTrendingMovies, getWatchHistory, type BrowseMovie } from '../../browse/api';
import { MovieCard } from '../../browse/components/MovieCard';
import { ApiError } from '../../../lib/client';
import { startStreaming } from '../../watch/api';
import '../../browse/browse.css';

type SectionState = { movies: BrowseMovie[]; loading: boolean; error: boolean };
const pending: SectionState = { movies: [], loading: true, error: false };

function MovieRow({ title, movies, loading, error, onPlay, preparingMovieId, empty }: { title: string; movies: BrowseMovie[]; loading: boolean; error: boolean; empty: string; onPlay: (movie: BrowseMovie) => void; preparingMovieId: string | null }) {
  const headingId = `${title.replace(/\s/g, '-').toLowerCase()}-heading`;
  return <section className="home-row" aria-labelledby={headingId}>
    <div className="home-row__heading"><h2 id={headingId}>{title}</h2><Link to="/browse">See all <span aria-hidden="true">›</span></Link></div>
    <p className="browse-visually-hidden" role="status" aria-atomic="true">
      {loading ? `Loading ${title.toLowerCase()}…` : error ? `Could not load ${title.toLowerCase()}. Please try again.` : movies.length ? `${title}: ${Math.min(movies.length, 6)} movies loaded.` : empty}
    </p>
    {loading ? <div className="home-row__loading">Loading {title.toLowerCase()}...</div>
      : error ? <div className="home-row__state home-row__state--error">We couldn’t load this section. Please try again.</div>
      : movies.length === 0 ? <div className="home-row__state">{empty}</div>
      : <div className="home-row__grid">{movies.slice(0, 6).map((movie) => <MovieCard key={movie.id} movie={movie} onPlay={onPlay} isPreparing={preparingMovieId === movie.id} showProgress={title === 'Continue Watching'} />)}</div>}
  </section>;
}

function TrendingHero({ movie, loading, onPlay, preparingMovieId }: { movie: BrowseMovie | undefined; loading: boolean; onPlay: (movie: BrowseMovie) => void; preparingMovieId: string | null }) {
  if (loading) return <section className="home-hero" aria-label="Loading featured movie" />;
  if (!movie) return null;
  const details = [movie.year, movie.genre, movie.rating !== null ? `★ ${movie.rating.toFixed(1)}` : null].filter(Boolean);
  return (
    <section className="home-hero" style={movie.backdropUrl || movie.posterUrl ? { backgroundImage: `url(${movie.backdropUrl ?? movie.posterUrl})` } : undefined} aria-labelledby="featured-title">
      <div className="home-hero__content">
        <span className="home-hero__eyebrow">Trending now</span>
        <h1 id="featured-title">{movie.title}</h1>
        {details.length > 0 && <div className="home-hero__details">{details.map((detail) => <span key={detail}>{detail}</span>)}</div>}
        {movie.summary && <p className="home-hero__summary">{movie.summary}</p>}
        <button className="home-hero__action" type="button" onClick={() => onPlay(movie)} disabled={preparingMovieId === movie.id}>
          <span aria-hidden="true">▶</span>{preparingMovieId === movie.id ? 'Checking availability…' : 'Watch Now'}
        </button>
      </div>
    </section>
  );
}

export function Dashboard() {
  const navigate = useNavigate();
  const { isAuthenticated } = useAuth();
  const [continueWatching, setContinueWatching] = useState<SectionState>(pending);
  const [trending, setTrending] = useState<SectionState>(pending);
  const [popular, setPopular] = useState<SectionState>(pending);
  const [topRated, setTopRated] = useState<SectionState>(pending);
  const [preparingMovieId, setPreparingMovieId] = useState<string | null>(null);
  const [notice, setNotice] = useState<{ title: string; description: string } | null>(null);
  const playButtonRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    let cancelled = false;
    const load = async (fetcher: () => Promise<BrowseMovie[]>, setState: (state: SectionState) => void, transform?: (items: BrowseMovie[]) => BrowseMovie[]) => {
      try { const movies = await fetcher(); if (!cancelled) setState({ movies: transform ? transform(movies) : movies, loading: false, error: false }); }
      catch { if (!cancelled) setState({ movies: [], loading: false, error: true }); }
    };
    if (isAuthenticated) {
      void load(getWatchHistory, setContinueWatching, (items) => items.filter((movie) => !movie.completed));
    } else {
      setContinueWatching({ movies: [], loading: false, error: false });
    }
    void load(getTrendingMovies, setTrending);
    void load(getPopularMovies, setPopular);
    void load(getTopRatedMovies, setTopRated);
    return () => { cancelled = true; };
  }, [isAuthenticated]);

  const play = async (movie: BrowseMovie) => {
    if (!isAuthenticated) {
      navigate('/login');
      return;
    }
    playButtonRef.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    setPreparingMovieId(movie.id);
    try {
      const job = await startStreaming(movie);
      if (!job.job_id) {
        setNotice({ title: 'No torrent available yet', description: `“${movie.title}” is in the library, but a playable torrent is not available right now.` });
        return;
      }
      const watchTmdbId = movie.tmdbId!;
      sessionStorage.setItem(`nightflex:watch-movie:${watchTmdbId}`, JSON.stringify(movie));
      navigate(`/watch/${encodeURIComponent(watchTmdbId)}`, { state: { movie, jobId: job.job_id } });
    } catch (error) {
      setNotice(error instanceof ApiError && error.status === 404
        ? { title: 'No torrent available yet', description: `“${movie.title}” is in the library, but a playable torrent is not available right now.` }
        : { title: 'Availability check failed', description: 'We could not check this title right now. Please browse another movie or try again shortly.' });
    }
    finally { setPreparingMovieId(null); }
  };

  return <section className="home-page">
    <p className="browse-visually-hidden" role="status" aria-atomic="true">{preparingMovieId ? 'Checking movie availability…' : ''}</p>
    <TrendingHero movie={trending.movies[0]} loading={trending.loading} onPlay={play} preparingMovieId={preparingMovieId} />
    {isAuthenticated && <MovieRow title="Continue Watching" {...continueWatching} onPlay={play} preparingMovieId={preparingMovieId} empty="No movies to continue watching." />}
    <MovieRow title="Trending Now" {...trending} onPlay={play} preparingMovieId={preparingMovieId} empty="No trending movies are available right now." />
    <MovieRow title="Most Popular" {...popular} onPlay={play} preparingMovieId={preparingMovieId} empty="No popular movies are available right now." />
    <MovieRow title="Top Rated" {...topRated} onPlay={play} preparingMovieId={preparingMovieId} empty="No top-rated movies are available right now." />
    <NoTorrentDialog open={Boolean(notice)} title={notice?.title ?? ''} description={notice?.description ?? ''} returnFocusTo={playButtonRef.current} onClose={() => setNotice(null)} onBrowse={() => { setNotice(null); navigate('/browse'); }} />
  </section>;
}
