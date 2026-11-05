import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../../../hooks/auth/useAuth';
import { NoTorrentDialog } from '../../../components/NoTorrentDialog';
import {
  getMoviesForFilter,
  userIdFromAccessToken,
  type BrowseFilter,
  type BrowseMovie,
} from '../api';
import { useWatchMovie } from '../useWatchMovie';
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
  const { play, preparingMovieId, dialogProps } = useWatchMovie();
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
              onPlay={play}
              isPreparing={preparingMovieId === movie.id}
              showProgress={activeFilter === 'continue'}
            />
          ))}
        </div>
      )}
      <NoTorrentDialog {...dialogProps} onBrowse={dialogProps.onClose} />
    </section>
  );
}
