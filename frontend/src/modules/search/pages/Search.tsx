import { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { NoTorrentDialog } from '../../../components/NoTorrentDialog';
import { searchMovies, type BrowseMovie, type TorrentSearchPage } from '../../browse/api';
import { MovieCard } from '../../browse/components/MovieCard';
import { SearchBar } from '../../browse/components/SearchBar';
import { ApiError } from '../../../lib/client';
import { startStreaming } from '../../watch/api';
import { normalizeSearchQuery } from '../../../lib/validation';
import '../../browse/browse.css';

function pageFromParam(value: string | null): number {
  const page = Number(value);
  return Number.isSafeInteger(page) && page > 0 && page <= 500 ? page : 1;
}

type SortOrder = 'relevance' | 'rating' | 'year' | 'title';

function sortFromParam(value: string | null): SortOrder {
  return value === 'rating' || value === 'year' || value === 'title' ? value : 'relevance';
}

export function Search() {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const query = normalizeSearchQuery(searchParams.get('query') ?? '');
  const page = pageFromParam(searchParams.get('page'));
  const year = /^\d{4}$/.test(searchParams.get('year') ?? '') ? searchParams.get('year')! : '';
  const sort = sortFromParam(searchParams.get('sort'));
  const [input, setInput] = useState(query);
  const [result, setResult] = useState<TorrentSearchPage | null>(null);
  const [isLoading, setIsLoading] = useState(Boolean(query));
  const [error, setError] = useState(false);
  const [preparingMovieId, setPreparingMovieId] = useState<string | null>(null);
  const [notice, setNotice] = useState<{ title: string; description: string } | null>(null);
  const playButtonRef = useRef<HTMLElement | null>(null);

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
  }, [page, query]);

  const submitSearch = () => {
    const nextQuery = normalizeSearchQuery(input);
    if (!nextQuery) return;
    setSearchParams({ query: nextQuery, page: '1' });
  };

  const changePage = (nextPage: number) => {
    const next = new URLSearchParams(searchParams);
    next.set('page', String(nextPage));
    setSearchParams(next);
  };

  const setSearchOption = (name: 'year' | 'sort', value: string) => {
    const next = new URLSearchParams(searchParams);
    if (value) next.set(name, value);
    else next.delete(name);
    next.set('page', '1');
    setSearchParams(next);
  };

  const handlePlay = async (movie: BrowseMovie) => {
    playButtonRef.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    setPreparingMovieId(movie.id);
    try {
      const job = await startStreaming(movie);
      if (!job.job_id) {
        setNotice({ title: 'No torrent available yet', description: `“${movie.title}” is not streamable right now.` });
        return;
      }
      const watchTmdbId = movie.tmdbId!;
      sessionStorage.setItem(`nightflex:watch-movie:${watchTmdbId}`, JSON.stringify(movie));
      navigate(`/watch/${encodeURIComponent(watchTmdbId)}`, { state: { movie, jobId: job.job_id } });
    } catch (error) {
      setNotice(error instanceof ApiError && error.status === 404
        ? { title: 'No torrent available yet', description: `“${movie.title}” is not streamable right now.` }
        : { title: 'Availability check failed', description: 'We could not check this title right now. Please browse another movie shortly.' });
    } finally {
      setPreparingMovieId(null);
    }
  };

  const movies = result?.movies ?? [];
  const years = useMemo(() => [...new Set(movies.flatMap((movie) => movie.year ? [movie.year] : []))]
    .sort((first, second) => Number(second) - Number(first)), [movies]);
  const visibleMovies = useMemo(() => movies
    .filter((movie) => !year || movie.year === year)
    .sort((first, second) => {
      if (sort === 'rating') return (second.rating ?? -1) - (first.rating ?? -1);
      if (sort === 'year') return Number(second.year ?? 0) - Number(first.year ?? 0);
      if (sort === 'title') return first.title.localeCompare(second.title);
      return 0;
    }), [movies, sort, year]);
  const totalPages = Math.min(500, Math.max(page, Math.ceil((result?.totalResults ?? 0) / 20)));
  const canGoNext = page < totalPages;
  const pageStart = Math.max(1, page - 2);
  const pageEnd = Math.min(totalPages, page + 2);
  const visiblePages = Array.from({ length: Math.max(0, pageEnd - pageStart + 1) }, (_, index) => pageStart + index);

  const pagination = totalPages > 1 && (
    <nav className="browse-pagination" aria-label="Search pages">
      <button type="button" onClick={() => changePage(page - 1)} disabled={page === 1}>Previous</button>
      {pageStart > 1 && <><button type="button" onClick={() => changePage(1)} aria-label="Page 1">1</button><span aria-hidden="true">…</span></>}
      {visiblePages.map((pageNumber) => (
        <button
          key={pageNumber}
          type="button"
          onClick={() => changePage(pageNumber)}
          className={pageNumber === page ? 'browse-pagination__page browse-pagination__page--active' : 'browse-pagination__page'}
          aria-current={pageNumber === page ? 'page' : undefined}
          aria-label={`Page ${pageNumber}`}
        >{pageNumber}</button>
      ))}
      {pageEnd < totalPages && <><span aria-hidden="true">…</span><button type="button" onClick={() => changePage(totalPages)} aria-label={`Page ${totalPages}`}>{totalPages}</button></>}
      <button type="button" onClick={() => changePage(page + 1)} disabled={!canGoNext}>Next</button>
    </nav>
  );

  return (
    <section className="browse-page browse-search-page wrap-anywhere">
      <header className="browse-page__header">
        <h1>Search</h1>
        <p>{query ? 'Search movies from TMDB' : 'Find a movie to watch'}</p>
      </header>

      <SearchBar value={input} onChange={setInput} onSubmit={submitSearch} />
      <p className="browse-visually-hidden" role="status" aria-atomic="true">
        {preparingMovieId ? 'Checking movie availability…' : !query ? '' : isLoading ? 'Searching movies…' : error ? 'Search failed. Please try again.' : `${result?.totalResults ?? 0} results for ${query}. Showing ${visibleMovies.length} movies on page ${page}.`}
      </p>

      {query && !isLoading && !error && <div className="browse-search-controls" aria-label="Search filters">
        <label>Release year
          <select value={year} onChange={(event) => setSearchOption('year', event.target.value)}>
            <option value="">All years</option>
            {years.map((option) => <option key={option} value={option}>{option}</option>)}
          </select>
        </label>
        <label>Sort by
          <select value={sort} onChange={(event) => setSearchOption('sort', event.target.value === 'relevance' ? '' : event.target.value)}>
            <option value="relevance">Relevance</option>
            <option value="rating">Rating: high to low</option>
            <option value="year">Release date: newest</option>
            <option value="title">Title: A to Z</option>
          </select>
        </label>
      </div>}

      {query && <div className="browse-results-header"><h2>Results for “{query}”</h2>{!isLoading && !error && <span>{visibleMovies.length} shown on this page</span>}</div>}

      {!query ? <div className="browse-state">Enter a title to search movies.</div> : isLoading ? (
        <div className="browse-grid" aria-label="Searching titles">{Array.from({ length: 12 }, (_, index) => <div className="browse-skeleton" key={index} />)}</div>
      ) : error ? <div className="browse-state browse-state--error">We couldn’t search movies. Please try again.</div> : movies.length === 0 ? (
        <><div className="browse-state">No movies found for “{query}”. Try another title.</div>{pagination}</>
      ) : visibleMovies.length === 0 ? (
        <><div className="browse-state">No titles match this year on the current page. Try another year or page.</div>{pagination}</>
      ) : (
        <>
          <div className="browse-grid">
            {visibleMovies.map((movie) => <MovieCard key={movie.id} movie={movie} onPlay={handlePlay} isPreparing={preparingMovieId === movie.id} />)}
          </div>
          {pagination}
        </>
      )}
      <NoTorrentDialog open={Boolean(notice)} title={notice?.title ?? ''} description={notice?.description ?? ''} returnFocusTo={playButtonRef.current} onClose={() => setNotice(null)} onBrowse={() => { setNotice(null); navigate('/browse'); }} />
    </section>
  );
}
