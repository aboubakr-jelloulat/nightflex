import { ApiError, apiJson } from '../../lib/client';
import { normalizeSearchQuery, sanitizeDisplayText } from '../../lib/validation';

const MOVIES_API = '/api/v1/movies';
const WATCH_HISTORY_API = '/api/v1/watch-history';
const SAVED_MOVIES_API = '/api/v1/saved-movies';

export type BrowseFilter = 'trending' | 'popular' | 'topRated' | 'continue' | 'saved';

export interface TorrentCandidate {
  tmdb_id: string | null;
  source: string | null;
  magnet: string | null;
  torrent_url: string | null;
  size: string | null;
}

export interface BrowseMovie {
  id: string;
  title: string;
  posterUrl: string | null;
  backdropUrl: string | null;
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
  savedMovieId?: string;
  torrents?: TorrentCandidate[];
}

interface DiscoveryMovie {
  id?: string | number;
  title?: string;
  poster_url?: string | null;
  poster_path?: string | null;
  backdrop_path?: string | null;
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
  tmdb_id: number;
  movie_title: string | null;
  movie_poster_path: string | null;
  magnet_uri: string | null;
  torrent_url: string | null;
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

/** Removes torrent-release metadata while preserving the readable release title. */
function cleanTorrentTitle(value: string | null | undefined): string {
  const title = sanitizeDisplayText(value, 300);
  if (!title) return '';

  const withoutExtension = title.replace(/\.(?:mkv|mp4|avi|mov|webm|m4v)$/i, '');
  const metadata = /(?:[._\s-]+)(?:19\d{2}|20\d{2}|2160p|1080p|720p|480p|web[._\s-]?(?:dl|rip)|blu[._\s-]?ray|brrip|webrip|x26[45]|h\.?26[45]|hevc|aac\d?(?:\.\d)?)(?=$|[._\s-])/i.exec(withoutExtension);
  const cleaned = metadata ? withoutExtension.slice(0, metadata.index) : withoutExtension;
  return cleaned.replace(/[._\s-]+$/, '') || title;
}

/**
 * Search results may contain TMDB or YTS artwork. Keep this an explicit
 * allowlist: untrusted API text must never choose an arbitrary image origin
 * or a same-origin application route.
 */
function safeMediaUrl(value: string | null | undefined): string | null {
  if (!value) return null;
  try {
    const url = new URL(value.startsWith('//') ? `https:${value}` : value);
    const isApprovedHost = url.hostname === 'image.tmdb.org' || url.hostname === 'yts.gg' || url.hostname === 'img.yts.gg';
    return url.protocol === 'https:' && isApprovedHost && !url.username && !url.password ? url.href : null;
  } catch {
    return null;
  }
}

function tmdbBackdropUrl(path: string | null | undefined): string | null {
  if (!path || !/^\/[A-Za-z0-9_-]+\.(?:avif|jpe?g|png|webp)$/i.test(path)) return null;
  return `https://image.tmdb.org/t/p/original${path}`;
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
    id: sanitizeDisplayText(String(movie.id ?? movie.title ?? crypto.randomUUID()), 160),
    title: sanitizeDisplayText(movie.title, 300) || 'Untitled movie',
    // Discovery already gives poster_url. poster_path is deliberately not expanded
    // here because the gateway response is the source of truth for display URLs.
    posterUrl: safeMediaUrl(movie.poster_url ?? movie.poster_path),
    backdropUrl: tmdbBackdropUrl(movie.backdrop_path),
    year: yearFromDate(movie.release_date),
    genre: movie.genres?.map((genre) => sanitizeDisplayText(genre.name, 48)).filter(Boolean).join(', ').slice(0, 200) || null,
    rating: safeRating(movie.vote_average),
    isNew: isRecentRelease(movie.release_date),
    is4k: false,
    watched: false,
    progressPercentage: null,
    progressSeconds: null,
    completed: false,
    lastWatchedAt: null,
    tmdbId: movie.id === undefined ? null : String(movie.id),
    summary: sanitizeDisplayText(movie.overview, 2_000) || null,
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
    id: sanitizeDisplayText(String(movie.tmdb_id ?? movie.identifier ?? movie.title ?? crypto.randomUUID()), 160),
    title: cleanTorrentTitle(movie.title) || 'Untitled movie',
    posterUrl: safeMediaUrl(movie.poster),
    backdropUrl: null,
    year: movie.year ? sanitizeDisplayText(String(movie.year), 12) || null : null,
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
    summary: sanitizeDisplayText(movie.summary, 2_000) || null,
    source: sanitizeDisplayText(movie.source, 100) || null,
    torrentUrl: movie.torrent_url ?? null,
    magnet: movie.magnet ?? null,
    size: movie.size ?? null,
    seeders: safeCount(movie.seeders),
    leechers: safeCount(movie.leechers),
  };
}

function normalizeWatchHistoryMovie(movie: WatchHistoryMovie): BrowseMovie {
  return {
    id: String(movie.tmdb_id),
    title: cleanTorrentTitle(movie.movie_title) || 'Untitled movie',
    // Older history rows may contain arbitrary display paths. Preserve artwork
    // only when it still matches the same explicit provider allowlist.
    posterUrl: safeMediaUrl(movie.movie_poster_path),
    backdropUrl: null,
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
    tmdbId: String(movie.tmdb_id),
    summary: null,
    source: null,
    torrentUrl: movie.torrent_url,
    magnet: movie.magnet_uri,
    size: null,
    seeders: null,
    leechers: null,
  };
}

interface SavedMovie {
  id: string;
  tmdb_id: number;
  movie_title: string | null;
  movie_poster_path: string | null;
  magnet_uri: string | null;
  torrent_url: string | null;
}

interface SavedMovieResponse {
  items: SavedMovie[];
  total: number;
  skip: number;
  limit: number;
  has_more: boolean;
}

let catalogueArtworkPromise: Promise<Map<string, BrowseMovie>> | null = null;

async function getCatalogueArtwork(): Promise<Map<string, BrowseMovie>> {
  if (!catalogueArtworkPromise) {
    catalogueArtworkPromise = Promise.allSettled([
      getTrendingMovies(),
      getPopularMovies(),
      getTopRatedMovies(),
    ]).then((results) => {
      const artwork = new Map<string, BrowseMovie>();
      for (const result of results) {
        if (result.status !== 'fulfilled') continue;
        for (const movie of result.value) {
          if (movie.tmdbId && movie.posterUrl && !artwork.has(movie.tmdbId)) {
            artwork.set(movie.tmdbId, movie);
          }
        }
      }
      return artwork;
    });
  }
  return catalogueArtworkPromise;
}

/** Backfills artwork omitted by older saved/history rows using public catalogue data. */
async function hydrateMissingArtwork(movies: BrowseMovie[]): Promise<BrowseMovie[]> {
  if (!movies.some((movie) => !movie.posterUrl && movie.tmdbId)) return movies;
  try {
    const artwork = await getCatalogueArtwork();
    if (!artwork.size) return movies;
    return movies.map((movie) => {
      if (movie.posterUrl || !movie.tmdbId) return movie;
      const metadata = artwork.get(movie.tmdbId);
      if (!metadata) return movie;
      return {
        ...movie,
        posterUrl: metadata.posterUrl,
        backdropUrl: metadata.backdropUrl,
        year: movie.year ?? metadata.year,
        genre: movie.genre ?? metadata.genre,
        rating: movie.rating ?? metadata.rating,
        summary: movie.summary ?? metadata.summary,
      };
    });
  } catch {
    return movies;
  }
}

function normalizeSavedMovie(movie: SavedMovie): BrowseMovie {
  return {
    id: String(movie.tmdb_id), title: cleanTorrentTitle(movie.movie_title) || 'Untitled movie',
    posterUrl: safeMediaUrl(movie.movie_poster_path), backdropUrl: null, year: null, genre: null, rating: null,
    isNew: false, is4k: false, watched: false, progressPercentage: null,
    progressSeconds: null, completed: false, lastWatchedAt: null,
    tmdbId: String(movie.tmdb_id), summary: null, source: null,
    torrentUrl: movie.torrent_url, magnet: movie.magnet_uri, size: null,
    seeders: null, leechers: null,
    savedMovieId: movie.id,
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

/** The discovery service currently exposes one newest TMDB record, not a paginated releases feed. */
export async function getLatestMovies(): Promise<BrowseMovie[]> {
  const response = await apiJson<DiscoveryMovie | null>(`${MOVIES_API}/latest`);
  return response ? [normalizeDiscoveryMovie(response)] : [];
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
  const normalizedQuery = normalizeSearchQuery(query);
  const normalizedPage = Number.isSafeInteger(page) && page > 0 && page <= 500 ? page : 1;
  if (!normalizedQuery) {
    return { query: '', page: normalizedPage, totalResults: 0, movies: [] };
  }
  const response = await apiJson<TorrentSearchResponse>(
    `${MOVIES_API}/search?query=${encodeURIComponent(normalizedQuery)}&page=${normalizedPage}`,
  );
  return {
    query: normalizeSearchQuery(response.query ?? normalizedQuery),
    page: response.page ?? normalizedPage,
    totalResults: response.total_results ?? 0,
    movies: (response.results ?? []).map(normalizeSearchMovie),
  };
}

function hasTorrentSource(movie: BrowseMovie): boolean {
  return Boolean(movie.magnet || movie.torrentUrl);
}

function comparableTitle(title: string): string {
  return title.toLocaleLowerCase().replace(/[^\p{L}\p{N}]+/gu, ' ').trim();
}

// Find a streaming movie based on its TMDB ID or title.
export async function findStreamingMovie(movie: BrowseMovie): Promise<BrowseMovie | null> {
  const existingSource = hasTorrentSource(movie);
  // A history/saved record only stores playback fields. Reuse the existing
  // search response (without altering discovery) to restore its synopsis and
  // poster when a matching torrent index record is still available.
  try {
    const { movies } = await searchMovies(movie.title);
    const playableMovies = movies.filter(hasTorrentSource);
    const candidate = playableMovies.find(
      (item) => item.tmdbId === movie.tmdbId && hasTorrentSource(item),
    ) ?? playableMovies.find((item) => comparableTitle(item.title) === comparableTitle(movie.title))
      ?? playableMovies[0];
    if (candidate) {
      return {
        ...candidate,
        id: movie.id,
        title: movie.title,
        tmdbId: movie.tmdbId ?? candidate.tmdbId,
        magnet: movie.magnet ?? candidate.magnet,
        torrentUrl: movie.torrentUrl ?? candidate.torrentUrl,
        // Send every candidate; source selection belongs to the torrent service.
        torrents: playableMovies.map((item) => ({
          tmdb_id: item.tmdbId,
          source: item.source,
          magnet: item.magnet,
          torrent_url: item.torrentUrl,
          size: item.size,
        })),
        progressPercentage: movie.progressPercentage,
        progressSeconds: movie.progressSeconds,
        completed: movie.completed,
        lastWatchedAt: movie.lastWatchedAt,
        savedMovieId: movie.savedMovieId,
      };
    }
  } catch {
    // A saved source remains playable even when the optional metadata lookup
    // is temporarily unavailable.
    if (existingSource) return movie;
    throw new Error('TORRENT_SEARCH_FAILED');
  }
  return existingSource ? movie : null;
}


export async function getWatchHistory(): Promise<BrowseMovie[]> {
  const response = await apiJson<WatchHistoryResponse>(
    `${WATCH_HISTORY_API}/me?offset=0&limit=20`,
  );
  return hydrateMissingArtwork(response.items.map(normalizeWatchHistoryMovie));
}

export async function getSavedMovies(): Promise<BrowseMovie[]> {
  const response = await apiJson<SavedMovieResponse>(`${SAVED_MOVIES_API}/me?offset=0&limit=100`);
  return hydrateMissingArtwork(response.items.map(normalizeSavedMovie));
}

export async function saveMovie(movie: BrowseMovie): Promise<void> {
  const tmdbId = Number(movie.tmdbId ?? movie.id);
  if (!Number.isSafeInteger(tmdbId) || tmdbId <= 0) throw new Error('SAVE_UNAVAILABLE');
  try {
    await apiJson(`${SAVED_MOVIES_API}/`, {
      method: 'POST',
      body: JSON.stringify({ tmdb_id: tmdbId, movie_title: movie.title, movie_poster_path: movie.posterUrl,
        magnet_uri: movie.magnet, torrent_url: movie.torrentUrl }),
    });
  } catch (error) {
    // Saving is idempotent for the UI: a duplicate means this title is already
    // saved, often because the initial saved-list request finished after a click.
    if (error instanceof ApiError && error.status === 409) return;
    throw error;
  }
}

export async function removeSavedMovie(savedMovieId: string): Promise<void> {
  await apiJson(`${SAVED_MOVIES_API}/${encodeURIComponent(savedMovieId)}`, { method: 'DELETE' });
}

export async function getMoviesForFilter(
  filter: BrowseFilter,
  userId: string | null,
): Promise<BrowseMovie[]> {
  if (filter === 'saved') {
    if (!userId) throw new Error('AUTHENTICATION_REQUIRED');
    return getSavedMovies();
  }
  if (filter === 'trending') return getTrendingMovies();
  if (filter === 'popular') return getPopularMovies();
  if (filter === 'topRated') return getTopRatedMovies();

  if (!userId) {
    throw new Error('AUTHENTICATION_REQUIRED');
  }

  const history = await getWatchHistory();
  return filter === 'continue'
    ? history.filter((movie) => !movie.completed && (movie.progressSeconds ?? 0) > 0)
    : history;
}
