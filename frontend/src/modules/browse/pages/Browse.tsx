import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../../../hooks/auth/useAuth';
import { NoTorrentDialog } from '../../../components/NoTorrentDialog';
import {
  getMoviesForFilter,
  findStreamingMovie,
  userIdFromAccessToken,
  type BrowseFilter,
  type BrowseMovie,
} from '../api';
import { FilterTabs } from '../components/FilterTabs';
import { MovieCard } from '../components/MovieCard';
import { SearchBar } from '../components/SearchBar';
import { normalizeSearchQuery } from '../../../lib/validation';
import '../browse.css';

const filterLabels: Record<BrowseFilter, string> = {
  trending: 'Trending Now',
  popular: 'Most Popular',
  topRated: 'Top Rated',
  continue: 'Continue Watching',
  saved: 'Saved',
};

function LoadingGrid() {
  return (
    <div className="browse-grid" role="status" aria-live="polite" aria-label="Loading titles">
      <span className="browse-visually-hidden">Loading titles</span>
      {Array.from({ length: 12 }, (_, index) => <div className="browse-skeleton" key={index} />)}
    </div>
  );
}

export function Browse() {
  const { accessToken } = useAuth();
  const navigate = useNavigate();
  const [activeFilter, setActiveFilter] = useState<BrowseFilter>('trending');
  const [query, setQuery] = useState('');
  const [movies, setMovies] = useState<BrowseMovie[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<'auth' | 'request' | null>(null);
  const [notice, setNotice] = useState<{ title: string; description: string } | null>(null);
  const [preparingMovieId, setPreparingMovieId] = useState<string | null>(null);
  const [requestVersion, setRequestVersion] = useState(0);

  const userId = userIdFromAccessToken(accessToken);
  useEffect(() => {
    let cancelled = false;
    setIsLoading(true);
    setError(null);
    void getMoviesForFilter(activeFilter, userId)
      .then((results) => {
        if (!cancelled) setMovies(results);
      })
      .catch((requestError: unknown) => {
        if (cancelled) return;
        setMovies([]);
        setError(requestError instanceof Error && requestError.message === 'AUTHENTICATION_REQUIRED' ? 'auth' : 'request');
      })
      .finally(() => {
        if (!cancelled) setIsLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [activeFilter, requestVersion, userId]);

  const handleFilterChange = (filter: BrowseFilter) => {
    setActiveFilter(filter);
  };

  const handleSearch = () => {
    const searchQuery = normalizeSearchQuery(query);
    if (!searchQuery) return;
    navigate(`/search?query=${encodeURIComponent(searchQuery)}&page=1`);
  };

  /*
    block the play button while we check if the movie has a playable torrent.
    search for the torrent. 
    if a torrent is found, navigate to the watch page with the movie's tmdbId.
    if no torrent is found, show a notice dialog with the message "No torrent available yet".
  */
  const handlePlay = async (movie: BrowseMovie) => {
    setPreparingMovieId(movie.id);
    try {
      const streamingMovie = await findStreamingMovie(movie);
      if (!streamingMovie?.tmdbId) {
        setNotice({ title: 'No torrent available yet', description: `“${movie.title}” does not have a playable torrent at the moment.` });
        return;
      }

      const watchTmdbId = streamingMovie.tmdbId;
      const storageKey = `nightflex:watch-movie:${watchTmdbId}`;
      sessionStorage.setItem(storageKey, JSON.stringify(streamingMovie));
      navigate(`/watch/${encodeURIComponent(watchTmdbId)}`, { state: { movie: streamingMovie } });
    } catch {
      setNotice({ title: 'Availability check failed', description: 'We could not check this title right now. Please try another movie shortly.' });
    } finally {
      setPreparingMovieId(null);
    }
  };

  const titleCount = movies.length;
  const sectionTitle = filterLabels[activeFilter];

  return (
    <section className="browse-page" aria-busy={isLoading}>
      <header className="browse-page__header">
        <h1>Browse Library</h1>
        <p>{isLoading ? 'Loading titles...' : `${titleCount} ${titleCount === 1 ? 'title' : 'titles'} available`}</p>
      </header>

      <SearchBar value={query} onChange={setQuery} onSubmit={handleSearch} />
      <FilterTabs activeFilter={activeFilter} onChange={handleFilterChange} />

      <div className="browse-results-header">
        <h2>{sectionTitle}</h2>
        {!isLoading && !error && <span>{titleCount} {titleCount === 1 ? 'title' : 'titles'}</span>}
      </div>

      {isLoading ? <LoadingGrid /> : error === 'auth' ? (
        <div className="browse-state browse-state--error" role="alert">Sign in to view your watch history.</div>
      ) : error ? (
        <div className="browse-state browse-state--error" role="alert">
          <span>We couldn’t load these titles. Please try again.</span>
          <button type="button" className="browse-state__action" onClick={() => setRequestVersion((version) => version + 1)}>Try again</button>
        </div>
      ) : movies.length === 0 ? (
        <div className="browse-state">{activeFilter === 'saved' ? 'Save a title while watching to keep it here.' : 'No titles found. Try a different search or filter.'}</div>
      ) : (
        <div className="browse-grid">
          {movies.map((movie) => (
            <MovieCard
              key={movie.id}
              movie={movie}
              onPlay={handlePlay}
              isPreparing={preparingMovieId === movie.id}
              showProgress={activeFilter === 'continue'}
            />
          ))}
        </div>
      )}
      <NoTorrentDialog open={Boolean(notice)} title={notice?.title ?? ''} description={notice?.description ?? ''} onClose={() => setNotice(null)} onBrowse={() => setNotice(null)} />
    </section>
  );
}
