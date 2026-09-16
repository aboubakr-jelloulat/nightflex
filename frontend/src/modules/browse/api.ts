import { apiJson } from '../../lib/client';

const MOVIES_API = '/api/v1/movies';
const WATCH_HISTORY_API = '/api/v1/watch-history';
const SAVED_MOVIES_STORAGE_KEY = 'nightflex:saved-movies:v1';
const MAX_SAVED_MOVIES = 100;

export type BrowseFilter = 'trending' | 'popular' | 'topRated' | 'watched' | 'continue' | 'saved';

export interface BrowseMovie {
  id: string;
  title: string;
  posterUrl: string | null;
  year: string | null;
  genre: string | null;
  rating: number | null;
  isNew: boolean;
  is4k: boolean;
  watched: boolean;
  progressPercentage: number | null;
  progressSeconds: number | null;
  completed: boolean;
  lastWatchedAt: string | null;
  tmdbId: string | null;
  summary: string | null;
  source: string | null;
  torrentUrl: string | null;
  magnet: string | null;
  size: string | null;
  seeders: number | null;
  leechers: number | null;
}

function savedMovieKey(movie: BrowseMovie): string {
  return movie.tmdbId ?? movie.id;
}

/**
 * Saved titles are currently a browser preference; authentication tokens are
 * never stored alongside them. Keep a small bounded collection so this cannot
 * turn into an unbounded localStorage cache.
 */
export function getSavedMovies(): BrowseMovie[] {
  try {
    const value = localStorage.getItem(SAVED_MOVIES_STORAGE_KEY);
    if (!value) return [];
    const saved = JSON.parse(value) as unknown;
    return Array.isArray(saved)
      ? saved.filter((movie): movie is BrowseMovie => (
        typeof movie === 'object'
        && movie !== null
        && typeof (movie as BrowseMovie).id === 'string'
        && typeof (movie as BrowseMovie).title === 'string'
      )).slice(0, MAX_SAVED_MOVIES)
      : [];
  } catch {
    return [];
  }
}

export function isMovieSaved(movie: BrowseMovie): boolean {
  const key = savedMovieKey(movie);
  return getSavedMovies().some((saved) => savedMovieKey(saved) === key);
}

/** Returns true when the movie is saved after this call, false when removed. */
export function toggleSavedMovie(movie: BrowseMovie): boolean {
  const key = savedMovieKey(movie);
  const saved = getSavedMovies();
  const existingIndex = saved.findIndex((savedMovie) => savedMovieKey(savedMovie) === key);
  const next = existingIndex >= 0
    ? saved.filter((_, index) => index !== existingIndex)
    : [movie, ...saved].slice(0, MAX_SAVED_MOVIES);
  try {
    localStorage.setItem(SAVED_MOVIES_STORAGE_KEY, JSON.stringify(next));
  } catch {
    // Saving is a convenience feature; quota/privacy mode must not interrupt playback.
    return existingIndex >= 0;
  }
  return existingIndex < 0;
}

interface DiscoveryMovie {
  id?: string | number;
  title?: string;
  poster_url?: string | null;
  poster_path?: string | null;
  release_date?: string | null;
  vote_average?: number | null;
  overview?: string | null;
  genres?: Array<{ name?: string }>;
}

interface SearchMovie {
  tmdb_id?: string | number;
  identifier?: string;
  title?: string;
  poster?: string | null;
  rating?: number | null;
  year?: number | string | null;
  summary?: string | null;
  source?: string | null;
  torrent_url?: string | null;
  magnet?: string | null;
  size?: string | null;
  seeders?: number | null;
  leechers?: number | null;
}

interface WatchHistoryMovie {
  id: string;
  movie_id: string;
  movie_title: string | null;
  movie_poster_path: string | null;
  progress_seconds: number;
  movie_duration_seconds: number;
  completed: boolean;
  last_watched_at: string;
  progress_percentage: number;
}

interface WatchHistoryResponse {
  items: WatchHistoryMovie[];
  total: number;
  skip: number;
  limit: number;
  has_more: boolean;
}

function yearFromDate(value: string | null | undefined): string | null {
  const match = value?.match(/^\d{4}/);
  return match ? match[0] : null;
}

function safeRating(value: number | null | undefined): number | null {
  return typeof value === 'number' && Number.isFinite(value) ? value : null;
}

function safeCount(value: number | null | undefined): number | null {
  return typeof value === 'number' && Number.isFinite(value) ? value : null;
}

function isRecentRelease(value: string | null | undefined): boolean {
  if (!value) return false;
  const releaseDate = new Date(value);
  if (Number.isNaN(releaseDate.getTime())) return false;
  const oneYearAgo = new Date();
  oneYearAgo.setFullYear(oneYearAgo.getFullYear() - 1);
  return releaseDate >= oneYearAgo && releaseDate <= new Date();
}

function normalizeDiscoveryMovie(movie: DiscoveryMovie): BrowseMovie {
  return {
    id: String(movie.id ?? movie.title ?? crypto.randomUUID()),
    title: movie.title?.trim() || 'Untitled movie',
    // Discovery already gives poster_url. poster_path is deliberately not expanded
    // here because the gateway response is the source of truth for display URLs.
    posterUrl: movie.poster_url ?? movie.poster_path ?? null,
    year: yearFromDate(movie.release_date),
    genre: movie.genres?.map((genre) => genre.name).filter(Boolean).join(', ') || null,
    rating: safeRating(movie.vote_average),
    isNew: isRecentRelease(movie.release_date),
    is4k: false,
    watched: false,
    progressPercentage: null,
    progressSeconds: null,
    completed: false,
    lastWatchedAt: null,
    tmdbId: movie.id === undefined ? null : String(movie.id),
    summary: movie.overview?.trim() || null,
    source: null,
    torrentUrl: null,
    magnet: null,
    size: null,
    seeders: null,
    leechers: null,
  };
}

function normalizeSearchMovie(movie: SearchMovie): BrowseMovie {
  return {
    id: String(movie.tmdb_id ?? movie.identifier ?? movie.title ?? crypto.randomUUID()),
    title: movie.title?.trim() || 'Untitled movie',
    posterUrl: movie.poster ?? null,
    year: movie.year ? String(movie.year) : null,
    genre: null,
    rating: safeRating(movie.rating),
    isNew: false,
    is4k: false,
    watched: false,
    progressPercentage: null,
    progressSeconds: null,
    completed: false,
    lastWatchedAt: null,
    tmdbId: movie.tmdb_id === undefined ? null : String(movie.tmdb_id),
    summary: movie.summary?.trim() || null,
    source: movie.source?.trim() || null,
    torrentUrl: movie.torrent_url ?? null,
    magnet: movie.magnet ?? null,
    size: movie.size ?? null,
    seeders: safeCount(movie.seeders),
    leechers: safeCount(movie.leechers),
  };
}

function normalizeWatchHistoryMovie(movie: WatchHistoryMovie): BrowseMovie {
  return {
    id: movie.movie_id || movie.id,
    title: movie.movie_title?.trim() || 'Untitled movie',
    // Watch History stores the display path. It may be an absolute URL or a
    // gateway-served path; do not make assumptions about an image host here.
    posterUrl: movie.movie_poster_path ?? null,
    year: null,
    genre: null,
    rating: null,
    isNew: false,
    is4k: false,
    watched: movie.completed,
    progressPercentage: Math.max(0, Math.min(100, movie.progress_percentage)),
    progressSeconds: movie.progress_seconds,
    completed: movie.completed,
    lastWatchedAt: movie.last_watched_at,
    tmdbId: null,
    summary: null,
    source: null,
    torrentUrl: null,
    magnet: null,
    size: null,
    seeders: null,
    leechers: null,
  };
}

export function userIdFromAccessToken(accessToken: string | null): string | null {
  if (!accessToken) return null;
  try {
    const segment = accessToken.split('.')[1];
    if (!segment) return null;
    const base64 = segment.replace(/-/g, '+').replace(/_/g, '/');
    const payload = JSON.parse(atob(base64)) as { sub?: unknown };
    return typeof payload.sub === 'string' && payload.sub ? payload.sub : null;
  } catch {
    return null;
  }
}

export async function getTrendingMovies(): Promise<BrowseMovie[]> {
  const response = await apiJson<DiscoveryMovie[]>(`${MOVIES_API}/trending?time_window=week&page=1`);
  return response.map(normalizeDiscoveryMovie);
}

export async function getPopularMovies(): Promise<BrowseMovie[]> {
  const response = await apiJson<DiscoveryMovie[]>(`${MOVIES_API}/popular?page=1`);
  return response.map(normalizeDiscoveryMovie);
}

export async function getTopRatedMovies(): Promise<BrowseMovie[]> {
  const response = await apiJson<DiscoveryMovie[]>(`${MOVIES_API}/top-rated?page=1`);
  return response.map(normalizeDiscoveryMovie);
}

export interface TorrentSearchPage {
  query: string;
  page: number;
  totalResults: number;
  movies: BrowseMovie[];
}

interface TorrentSearchResponse {
  query?: string;
  page?: number;
  total_results?: number;
  results?: SearchMovie[];
}

export async function searchMovies(query: string, page = 1): Promise<TorrentSearchPage> {
  const response = await apiJson<TorrentSearchResponse>(
    `${MOVIES_API}/search?query=${encodeURIComponent(query)}&page=${page}`,
  );
  return {
    query: response.query ?? query,
    page: response.page ?? page,
    totalResults: response.total_results ?? 0,
    movies: (response.results ?? []).map(normalizeSearchMovie),
  };
}

function hasTorrentSource(movie: BrowseMovie): boolean {
  return Boolean(movie.magnet || movie.torrentUrl);
}

/**
 * Discovery lists only contain TMDB metadata. Resolve their torrent through the
 * existing gateway search flow when the viewer explicitly chooses to watch.
 */
export async function findStreamingMovie(movie: BrowseMovie): Promise<BrowseMovie | null> {
  if (movie.tmdbId && hasTorrentSource(movie)) return movie;

  const { movies: matches } = await searchMovies(movie.title);
  const sameTmdbMovie = matches.find((candidate) => candidate.tmdbId === movie.tmdbId && hasTorrentSource(candidate));
  if (sameTmdbMovie) return sameTmdbMovie;

  const sameTitle = matches.find(
    (candidate) => candidate.title.trim().toLocaleLowerCase() === movie.title.trim().toLocaleLowerCase() && hasTorrentSource(candidate),
  );
  return sameTitle ?? null;
}

export async function getWatchHistory(userId: string): Promise<BrowseMovie[]> {
  const response = await apiJson<WatchHistoryResponse>(
    `${WATCH_HISTORY_API}/user/${encodeURIComponent(userId)}?offset=0&limit=20`,
  );
  return response.items.map(normalizeWatchHistoryMovie);
}

export async function getMoviesForFilter(
  filter: BrowseFilter,
  userId: string | null,
): Promise<BrowseMovie[]> {
  if (filter === 'saved') return getSavedMovies();
  if (filter === 'trending') return getTrendingMovies();
  if (filter === 'popular') return getPopularMovies();
  if (filter === 'topRated') return getTopRatedMovies();

  if (!userId) {
    throw new Error('AUTHENTICATION_REQUIRED');
  }

  const history = await getWatchHistory(userId);
  return filter === 'continue'
    ? history.filter((movie) => !movie.completed && (movie.progressSeconds ?? 0) > 0)
    : history;
}
