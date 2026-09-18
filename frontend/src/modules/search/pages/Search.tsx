import { useEffect, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { findStreamingMovie, searchMovies, type BrowseMovie, type TorrentSearchPage } from '../../browse/api';
import { MovieCard } from '../../browse/components/MovieCard';
import { SearchBar } from '../../browse/components/SearchBar';
import '../../browse/browse.css';

function pageFromParam(value: string | null): number {
  const page = Number(value);
  return Number.isSafeInteger(page) && page > 0 && page <= 500 ? page : 1;
}

export function Search() {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const query = searchParams.get('query')?.trim().slice(0, 100) ?? '';
  const page = pageFromParam(searchParams.get('page'));
  const [input, setInput] = useState(query);
  const [result, setResult] = useState<TorrentSearchPage | null>(null);
  const [isLoading, setIsLoading] = useState(Boolean(query));
  const [error, setError] = useState(false);
  const [preparingMovieId, setPreparingMovieId] = useState<string | null>(null);
  const [playError, setPlayError] = useState<string | null>(null);

  useEffect(() => setInput(query), [query]);

  useEffect(() => {
    let cancelled = false;
    if (!query) {
      setResult(null);
      setError(false);
      setIsLoading(false);
      return () => { cancelled = true; };
    }

    setIsLoading(true);
    setError(false);
    // call searchMovies 
    void searchMovies(query, page) 
      .then((searchResult) => {
        if (!cancelled) setResult(searchResult);
      })
      .catch(() => {
        if (!cancelled) {
          setResult(null);
          setError(true);
        }
      })
      .finally(() => {
        if (!cancelled) setIsLoading(false);
      });
    return () => { cancelled = true; };
  }, [page, query]); // [page, query] dependency array ensures that the effect runs whenever the page or query changes

  
  const submitSearch = () => {
    const nextQuery = input.trim().slice(0, 100);
    if (!nextQuery) return;
    setSearchParams({ query: nextQuery, page: '1' });
  };

  const changePage = (nextPage: number) => {
    setSearchParams({ query, page: String(nextPage) });
  };

  // handlePlay function to find streaming movie 
  const handlePlay = async (movie: BrowseMovie) => {
    setPreparingMovieId(movie.id);
    setPlayError(null);
    try {
      const streamingMovie = await findStreamingMovie(movie);
      if (!streamingMovie?.tmdbId || !streamingMovie.posterUrl) {
        setPlayError('A stream is not available for this title yet. Try another result.');
        return;
      }
      // sessionStorage is used to store the streaming movie data so that it can be accessed on the watch page to send the data to the other page
      sessionStorage.setItem(`nightflex:watch-movie:${streamingMovie.tmdbId}`, JSON.stringify(streamingMovie));
      navigate(`/watch/${encodeURIComponent(streamingMovie.tmdbId)}`, { state: { movie: streamingMovie } });
    } catch {
      setPlayError('We couldn’t check streaming availability. Please try again.');
    } finally {
      setPreparingMovieId(null);
    }
  };

  const movies = result?.movies ?? [];
  const canGoNext = movies.length > 0;

  return (
    <section className="browse-page browse-search-page">
      <header className="browse-page__header">
        <h1>Search</h1>
        <p>{query ? 'Search the live torrent index' : 'Find a movie to watch'}</p>
      </header>

      <SearchBar value={input} onChange={setInput} onSubmit={submitSearch} />

      {playError && <div className="browse-inline-error" role="alert">{playError}</div>}

      {query && <div className="browse-results-header"><h2>Results for “{query}”</h2>{!isLoading && !error && <span>{result?.totalResults ?? 0} results</span>}</div>}

      {!query ? <div className="browse-state">Enter a title to search the torrent index.</div> : isLoading ? (
        <div className="browse-grid" aria-label="Searching titles">{Array.from({ length: 12 }, (_, index) => <div className="browse-skeleton" key={index} />)}</div>
      ) : error ? <div className="browse-state browse-state--error">We couldn’t search the torrent index. Please try again.</div> : movies.length === 0 ? (
        <div className="browse-state">No results for “{query}”. Try another title.</div>
      ) : (
        <>
          <div className="browse-grid">
            {movies.map((movie) => <MovieCard key={movie.id} movie={movie} onPlay={handlePlay} isPreparing={preparingMovieId === movie.id} />)}
          </div>
          <nav className="browse-pagination" aria-label="Search pages">
            <button type="button" onClick={() => changePage(page - 1)} disabled={page === 1}>Previous</button>
            <span>Page {page}</span>
            <button type="button" onClick={() => changePage(page + 1)} disabled={!canGoNext}>Next</button>
          </nav>
        </>
      )}
    </section>
  );
}
