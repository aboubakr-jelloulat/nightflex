import { ApiError, apiJson, apiUrl, waitForStreamAuthorization } from '../../lib/client';
import type { BrowseMovie } from '../browse/api';

const STREAM_API = '/api/v1/stream';
const COMMENTS_API = '/api/v1/comments';
const WATCH_HISTORY_API = '/api/v1/watch-history';
const COMMENTS_COLLECTION_API = `${COMMENTS_API}/`;
const WATCH_HISTORY_COLLECTION_API = `${WATCH_HISTORY_API}/`;

export interface StreamJob {
  job_id: string;
  status: 'ready' | 'downloading' | string;
}

export interface StreamJobStatus {
  status: string;
  progress: number;
  streamable: boolean;
  error: string | null;
  has_english_subtitle: boolean;
}

export interface MovieComment {
  id: string;
  user_id: string;
  username: string;
  tmdb_id: number;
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
  tmdb_id: number;
  movie_title: string | null;
  movie_poster_path: string | null;
  progress_seconds: number;
  movie_duration_seconds: number;
  completed: boolean;
  last_watched_at: string;
  progress_percentage: number;
}


/**
 * Start streaming a movie by sending a request to the streaming API.
 */
export async function startStreaming(movie: BrowseMovie): Promise<StreamJob> {
  if (!movie.tmdbId || (!movie.magnet && !movie.torrentUrl && !movie.torrents?.length)) {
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
      torrents: movie.torrents,
      year: Number.isInteger(numericYear) ? numericYear : undefined,
    }),
  });
}

/*
  Get the URL for streaming a movie by job ID.
*/
export function streamUrl(jobId: string): string {
  return apiUrl(`${STREAM_API}/watch/${encodeURIComponent(jobId)}`);
}

/**
 * Get the status of a streaming job by job ID.
 */
export function getStreamJobStatus(jobId: string): Promise<StreamJobStatus> {
  return apiJson<StreamJobStatus>(`${STREAM_API}/jobs/${encodeURIComponent(jobId)}`);
}

/**
 * Get the URL for downloading subtitles for a streaming job by job ID.
 */
export function subtitleUrl(jobId: string): string {
  return apiUrl(`${STREAM_API}/subtitles/${encodeURIComponent(jobId)}/english`);
}

/**
 * Wait for streaming authorization.
 * this function will resolve when the user is authorized to stream content.
 * It will reject if the user is not authorized.
 */

export function waitForStreamingAuthorization(): Promise<void> {
  return waitForStreamAuthorization();
}

/**
 * Get comments for a movie by TMDB ID, with optional pagination parameters.
 */
export function getComments(tmdbId: number, offset = 0, limit = 10): Promise<CommentPage> {
  return apiJson<CommentPage>(`${COMMENTS_API}/movie/${tmdbId}?offset=${offset}&limit=${limit}`);
}

export function createComment(data: { tmdbId: number; content: string }): Promise<MovieComment> {
  // Use FastAPI's canonical collection URL so an authenticated POST is never
  // redirected with a 307 before it reaches the comment handler.
  return apiJson<MovieComment>(COMMENTS_COLLECTION_API, {
    method: 'POST',
    body: JSON.stringify({
      tmdb_id: data.tmdbId,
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

export async function getExistingWatchHistory(tmdbId: number): Promise<WatchHistoryEntry | null> {
  try {
    return await apiJson<WatchHistoryEntry | null>(`${WATCH_HISTORY_API}/me/movie/${tmdbId}`);
  } catch (error) {
    // A missing record is normal before the first progress checkpoint.
    if (error instanceof ApiError && error.status === 404) return null;
    throw error;
  }
}

export function createWatchHistory(data: {
  tmdbId: number;
  movieTitle: string;
  posterPath: string | null;
  magnet: string | null;
  torrentUrl: string | null;
  progressSeconds: number;
  durationSeconds: number;
  completed: boolean;
}, keepalive = false): Promise<WatchHistoryEntry> {
  return apiJson<WatchHistoryEntry>(WATCH_HISTORY_COLLECTION_API, {
    method: 'POST',
    keepalive,
    body: JSON.stringify({
      tmdb_id: data.tmdbId,
      movie_title: data.movieTitle,
      movie_poster_path: data.posterPath,
      magnet_uri: data.magnet,
      torrent_url: data.torrentUrl,
      progress_seconds: data.progressSeconds,
      movie_duration_seconds: data.durationSeconds,
      completed: data.completed,
    }),
  }).catch(async (error: unknown) => {
    // A previous playback event or another tab may have created the row first.
    // Recover the row and update progress instead of leaving persistence stuck
    // in a repeated 409-conflict loop.
    if (error instanceof ApiError && error.status === 409) {
      const existing = await getExistingWatchHistory(data.tmdbId);
      if (existing) {
        return updateWatchHistory(existing.id, {
          progressSeconds: data.progressSeconds,
          completed: data.completed,
        }, keepalive);
      }
    }
    throw error;
  });
}

export function updateWatchHistory(
  watchHistoryId: string,
  data: { progressSeconds: number; completed: boolean },
  keepalive = false,
): Promise<WatchHistoryEntry> {
  return apiJson<WatchHistoryEntry>(`${WATCH_HISTORY_API}/${encodeURIComponent(watchHistoryId)}`, {
    method: 'PATCH',
    keepalive,
    body: JSON.stringify({ progress_seconds: data.progressSeconds, completed: data.completed }),
  });
}
