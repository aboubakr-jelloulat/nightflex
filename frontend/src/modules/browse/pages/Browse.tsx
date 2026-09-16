import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../../../hooks/auth/useAuth';
import {
  getMoviesForFilter,
  findStreamingMovie,
  searchMovies,
  userIdFromAccessToken,
  type BrowseFilter,
  type BrowseMovie,
} from '../api';
import { FilterTabs } from '../components/FilterTabs';
import { MovieCard } from '../components/MovieCard';
import { SearchBar } from '../components/SearchBar';
import '../browse.css';

const filterLabels: Record<BrowseFilter, string> = {
  trending: 'Trending Now',
  popular: 'Most Popular',
  topRated: 'Top Rated',
  watched: 'Watched',
  continue: 'Continue Watching',
  saved: 'Saved',
};

function LoadingGrid() {
  return (
    <div className="browse-grid" aria-label="Loading titles">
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
  const [playError, setPlayError] = useState<string | null>(null);
  const [preparingMovieId, setPreparingMovieId] = useState<string | null>(null);

  const userId = userIdFromAccessToken(accessToken);
  const trimmedQuery = query.trim();
  const isSearching = trimmedQuery.length > 0;

  useEffect(() => {
    let cancelled = false;
    const searchTimer = window.setTimeout(() => {
      if (activeFilter === 'saved' && !isSearching) {
        setMovies([]);
        setError(null);
        setIsLoading(false);
        return;
      }

      setIsLoading(true);
      setError(null);
      const request = isSearching
        ? searchMovies(trimmedQuery)
        : activeFilter === 'saved'
          ? Promise.resolve([])
          : getMoviesForFilter(activeFilter, userId);

      void request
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
    }, isSearching ? 350 : 0);

    return () => {
      cancelled = true;
      window.clearTimeout(searchTimer);
    };
  }, [activeFilter, isSearching, trimmedQuery, userId]);

  const handleFilterChange = (filter: BrowseFilter) => {
    setActiveFilter(filter);
    setQuery('');
  };

  const handlePlay = async (movie: BrowseMovie) => {
    setPreparingMovieId(movie.id);
    setPlayError(null);
    try {
      const streamingMovie = await findStreamingMovie(movie);
      if (!streamingMovie?.tmdbId || !streamingMovie.posterUrl) {
        setPlayError('A stream is not available for this title yet. Try another movie or search result.');
        return;
      }

      const storageKey = `nightflex:watch-movie:${streamingMovie.tmdbId}`;
      sessionStorage.setItem(storageKey, JSON.stringify(streamingMovie));
      navigate(`/watch/${encodeURIComponent(streamingMovie.tmdbId)}`, { state: { movie: streamingMovie } });
    } catch {
      setPlayError('We couldn’t check streaming availability. Please try again.');
    } finally {
      setPreparingMovieId(null);
    }
  };

  const titleCount = movies.length;
  const sectionTitle = isSearching ? `Search results for “${trimmedQuery}”` : filterLabels[activeFilter];

  return (
    <section className="browse-page">
      <header className="browse-page__header">
        <h1>Browse Library</h1>
        <p>{isLoading ? 'Loading titles...' : `${titleCount} ${titleCount === 1 ? 'title' : 'titles'} available`}</p>
      </header>

      <SearchBar value={query} onChange={setQuery} />
      <FilterTabs activeFilter={activeFilter} onChange={handleFilterChange} />

      {playError && <div className="browse-inline-error" role="alert">{playError}</div>}

      <div className="browse-results-header">
        <h2>{sectionTitle}</h2>
        {!isLoading && !error && <span>{titleCount} {titleCount === 1 ? 'title' : 'titles'}</span>}
      </div>

      {isLoading ? <LoadingGrid /> : error === 'auth' ? (
        <div className="browse-state browse-state--error">Sign in to view your watch history.</div>
      ) : error ? (
        <div className="browse-state browse-state--error">We couldn’t load these titles. Please try again.</div>
      ) : activeFilter === 'saved' && !isSearching ? (
        <div className="browse-state">Your saved titles will appear here.</div>
      ) : movies.length === 0 ? (
        <div className="browse-state">No titles found. Try a different search or filter.</div>
      ) : (
        <div className="browse-grid">
          {movies.map((movie) => (
            <MovieCard
              key={movie.id}
              movie={movie}
              onPlay={handlePlay}
              isPreparing={preparingMovieId === movie.id}
            />
          ))}
        </div>
      )}
    </section>
  );
}
