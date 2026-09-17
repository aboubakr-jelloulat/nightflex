import { apiFetch, apiJson, apiUrl } from '../../lib/client';
import type { BrowseMovie } from '../browse/api';

const STREAM_API = '/api/v1/stream';
const COMMENTS_API = '/api/v1/comments';
const WATCH_HISTORY_API = '/api/v1/watch-history';

export interface StreamJob {
  job_id: string;
  status: 'ready' | 'downloading' | string;
}

export interface StreamStatus {
  job_id: string;
  status: 'queued' | 'downloading' | 'streamable' | 'ready' | 'complete' | 'failed' | string;
  progress: number;
  streamable: boolean;
  num_peers: number;
  num_seeds: number;
  download_rate: number;
  error: string | null;
}

/** The torrent worker keeps live jobs in memory. The watch page can recover
 * from a worker restart by starting the same, resumable movie again. */
export class StreamJobNotFoundError extends Error {
  constructor() {
    super('Stream job not found');
    this.name = 'StreamJobNotFoundError';
  }
}

export interface CancelStreamResponse {
  cancelled: boolean;
  status: string;
}

export interface MovieComment {
  id: string;
  user_id: string;
  username: string;
  movie_id: string;
  content: string;
  created_at: string;
  updated_at: string;
}

export interface CommentPage {
  items: MovieComment[];
  total: number;
  skip: number;
  limit: number;
  has_more: boolean;
}

export interface WatchHistoryEntry {
  id: string;
  user_id: string;
  movie_id: string;
  movie_title: string | null;
  movie_poster_path: string | null;
  progress_seconds: number;
  movie_duration_seconds: number;
  completed: boolean;
  last_watched_at: string;
  progress_percentage: number;
}

interface WatchHistoryPage {
  items: WatchHistoryEntry[];
  total: number;
  skip: number;
  limit: number;
  has_more: boolean;
}

export function isSocialMovieId(value: string | null | undefined): value is string {
  return typeof value === 'string' && /^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i.test(value);
}

export async function startStreaming(movie: BrowseMovie): Promise<StreamJob> {
  if (!movie.tmdbId || !movie.posterUrl || (!movie.magnet && !movie.torrentUrl)) {
    throw new Error('STREAM_UNAVAILABLE');
  }

  const numericYear = movie.year ? Number(movie.year) : undefined;
  return apiJson<StreamJob>(`${STREAM_API}/start`, {
    method: 'POST',
    body: JSON.stringify({
      title: movie.title,
      magnet: movie.magnet ?? undefined,
      torrent_url: movie.torrentUrl ?? undefined,
      size: movie.size ?? undefined,
      poster: movie.posterUrl,
      tmdb_id: movie.tmdbId,
      year: Number.isInteger(numericYear) ? numericYear : undefined,
    }),
  });
}

export function streamUrl(jobId: string, attempt = 0): string {
  return apiUrl(`${STREAM_API}/watch/${encodeURIComponent(jobId)}?attempt=${attempt}`);
}

export async function getStreamStatus(jobId: string): Promise<StreamStatus> {
  const response = await apiFetch(`${STREAM_API}/jobs/${encodeURIComponent(jobId)}`);
  if (response.status === 404) {
    throw new StreamJobNotFoundError();
  }
  if (!response.ok) {
    throw new Error(`Unable to read stream status (${response.status})`);
  }
  return response.json() as Promise<StreamStatus>;
}

export function cancelStreaming(jobId: string): Promise<CancelStreamResponse> {
  return apiJson<CancelStreamResponse>(`${STREAM_API}/jobs/${encodeURIComponent(jobId)}/cancel`, {
    method: 'POST',
    keepalive: true,
  });
}

/** EventSource has no custom-header API; keep this same-origin/cookie-ready. */
export function streamEventsUrl(jobId: string): string {
  return apiUrl(`${STREAM_API}/jobs/${encodeURIComponent(jobId)}/events`);
}

export function getComments(movieId: string, offset = 0, limit = 10): Promise<CommentPage> {
  return apiJson<CommentPage>(`${COMMENTS_API}/movie/${encodeURIComponent(movieId)}?offset=${offset}&limit=${limit}`);
}

export function createComment(data: { userId: string; username: string; movieId: string; content: string }): Promise<MovieComment> {
  return apiJson<MovieComment>(COMMENTS_API, {
    method: 'POST',
    body: JSON.stringify({
      user_id: data.userId,
      username: data.username,
      movie_id: data.movieId,
      content: data.content,
    }),
  });
}

export function updateComment(commentId: string, content: string): Promise<MovieComment> {
  return apiJson<MovieComment>(`${COMMENTS_API}/${encodeURIComponent(commentId)}`, {
    method: 'PATCH',
    body: JSON.stringify({ content }),
  });
}

export function deleteComment(commentId: string): Promise<void> {
  return apiJson<void>(`${COMMENTS_API}/${encodeURIComponent(commentId)}`, { method: 'DELETE' });
}

export async function getExistingWatchHistory(userId: string, movieId: string): Promise<WatchHistoryEntry | null> {
  const response = await apiJson<WatchHistoryPage>(
    `${WATCH_HISTORY_API}/user/${encodeURIComponent(userId)}?offset=0&limit=100`,
  );
  return response.items.find((item) => item.movie_id === movieId) ?? null;
}

export function createWatchHistory(data: {
  userId: string;
  movieId: string;
  movieTitle: string;
  posterPath: string | null;
  progressSeconds: number;
  durationSeconds: number;
  completed: boolean;
}): Promise<WatchHistoryEntry> {
  return apiJson<WatchHistoryEntry>(WATCH_HISTORY_API, {
    method: 'POST',
    body: JSON.stringify({
      user_id: data.userId,
      movie_id: data.movieId,
      movie_title: data.movieTitle,
      movie_poster_path: data.posterPath,
      progress_seconds: data.progressSeconds,
      movie_duration_seconds: data.durationSeconds,
      completed: data.completed,
    }),
  });
}

export function updateWatchHistory(
  watchHistoryId: string,
  data: { progressSeconds: number; completed: boolean },
): Promise<WatchHistoryEntry> {
  return apiJson<WatchHistoryEntry>(`${WATCH_HISTORY_API}/${encodeURIComponent(watchHistoryId)}`, {
    method: 'PATCH',
    body: JSON.stringify({ progress_seconds: data.progressSeconds, completed: data.completed }),
  });
}
