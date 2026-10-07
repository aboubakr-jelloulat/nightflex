import { useEffect, useState, type FormEvent } from 'react';
import {
  createComment,
  deleteComment,
  getComments,
  type MovieComment,
  updateComment,
} from '../api';
import { getPublicProfileById, type PublicProfile } from '../../profile/api';
import { ApiError, apiUrl } from '../../../lib/client';

interface Viewer {
  id: string;
  username: string;
}

interface CommentsSectionProps {
  tmdbId: number | null;
  viewer: Viewer | null;
}

const MAX_COMMENT_LENGTH = 100;

function needsTruncation(content: string): boolean {
  return content.length > 80 || content.split(/\r?\n/).length > 3;
}

function commentDate(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? '' : date.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });
}

function initials(username: string): string {
  return username.trim().slice(0, 1).toUpperCase() || '?';
}

function profileAvatarUrl(profile: PublicProfile | undefined): string | null {
  if (!profile?.has_avatar || !profile.avatar_url) return null;
  try {
    return apiUrl(profile.avatar_url);
  } catch {
    return null;
  }
}

function commentActionError(error: unknown, fallback: string): string {
  if (error instanceof ApiError && error.status === 429) {
    return 'You’re doing that too quickly. Please wait a moment and try again.';
  }
  if (error instanceof ApiError && error.status === 503) {
    return 'Comments are temporarily unavailable. Please try again shortly.';
  }
  return fallback;
}

function CommentAvatar({ username, profile }: { username: string; profile?: PublicProfile }) {
  const [imageFailed, setImageFailed] = useState(false);
  const src = profileAvatarUrl(profile);

  return (
    <div className="watch-avatar watch-comment__avatar">
      {src && !imageFailed ? (
        <img src={src} alt={`${username}'s profile picture`} onError={() => setImageFailed(true)} />
      ) : (
        <span aria-label={`${username}'s profile picture is unavailable`}>{initials(username)}</span>
      )}
    </div>
  );
}

export function CommentsSection({ tmdbId, viewer }: CommentsSectionProps) {
  const [comments, setComments] = useState<MovieComment[]>([]);
  const [commentProfiles, setCommentProfiles] = useState<Record<string, PublicProfile>>({});
  const [hasMore, setHasMore] = useState(false);
  const [isLoading, setIsLoading] = useState(Boolean(tmdbId));
  const [isLoadingMore, setIsLoadingMore] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [content, setContent] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editingContent, setEditingContent] = useState('');
  const [deleteConfirmingId, setDeleteConfirmingId] = useState<string | null>(null);
  const [expandedComments, setExpandedComments] = useState<Set<string>>(() => new Set());
  const isCommentTooLong = content.length > MAX_COMMENT_LENGTH;
  const isEditTooLong = editingContent.length > MAX_COMMENT_LENGTH;

  useEffect(() => {
    let cancelled = false;
    setComments([]);
    setHasMore(false);
    setError(null);

    if (!tmdbId) {
      setIsLoading(false);
      return () => { cancelled = true; };
    }

    setIsLoading(true);
    void getComments(tmdbId)
      .then((page) => {
        if (!cancelled) {
          setComments(page.items);
          setHasMore(page.has_more);
        }
      })
      .catch(() => {
        if (!cancelled) setError('Comments are unavailable right now.');
      })
      .finally(() => {
        if (!cancelled) setIsLoading(false);
      });

    return () => { cancelled = true; };
  }, [tmdbId]);

  useEffect(() => {
    const missingUserIds = [...new Set(comments.map((comment) => comment.user_id))]
      .filter((userId) => !commentProfiles[userId]);
    if (missingUserIds.length === 0) return;

    let cancelled = false;
    void Promise.all(missingUserIds.map(async (userId) => {
      try {
        return [userId, await getPublicProfileById(userId)] as const;
      } catch {
        // A missing or unavailable profile should never hide a comment.
        return null;
      }
    })).then((profiles) => {
      if (cancelled) return;
      const availableProfiles = profiles.filter((profile): profile is readonly [string, PublicProfile] => profile !== null);
      if (availableProfiles.length === 0) return;
      setCommentProfiles((current) => ({ ...current, ...Object.fromEntries(availableProfiles) }));
    });

    return () => { cancelled = true; };
  }, [commentProfiles, comments]);

  if (!tmdbId) {
    return (
      <section className="watch-comments" aria-labelledby="comments-heading">
        <h2 id="comments-heading">Comments</h2>
        <p className="watch-comments__notice">Comments are unavailable because this title does not have a valid TMDB ID.</p>
      </section>
    );
  }

  const loadMore = async () => {
    setIsLoadingMore(true);
    try {
      const page = await getComments(tmdbId, comments.length);
      setComments((current) => [...current, ...page.items]);
      setHasMore(page.has_more);
    } catch {
      setError('More comments could not be loaded.');
    } finally {
      setIsLoadingMore(false);
    }
  };

  const submitComment = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!viewer || !content.trim()) return;
    if (isCommentTooLong) {
      setError(`Comment is too long. Please limit it to ${MAX_COMMENT_LENGTH} characters.`);
      return;
    }
    setIsSubmitting(true);
    setError(null);
    try {
      const comment = await createComment({ tmdbId, content: content.trim() });
      setComments((current) => [comment, ...current]);
      setContent('');
    } catch (error) {
      setError(commentActionError(error, 'Your comment could not be posted. Please try again.'));
    } finally {
      setIsSubmitting(false);
    }
  };

  const saveEdit = async (commentId: string) => {
    if (!editingContent.trim()) return;
    if (isEditTooLong) {
      setError(`Comment is too long. Please limit it to ${MAX_COMMENT_LENGTH} characters.`);
      return;
    }
    try {
      const updated = await updateComment(commentId, editingContent.trim());
      setComments((current) => current.map((comment) => comment.id === commentId ? updated : comment));
      setEditingId(null);
      setEditingContent('');
    } catch (error) {
      setError(commentActionError(error, 'Your edit could not be saved. Please try again.'));
    }
  };

  const removeComment = async (commentId: string) => {
    try {
      await deleteComment(commentId);
      setComments((current) => current.filter((comment) => comment.id !== commentId));
      setDeleteConfirmingId(null);
    } catch {
      setError('This comment could not be deleted. Please try again.');
    }
  };

  return (
    <section className="watch-comments" aria-labelledby="comments-heading">
      {viewer ? (
        <form className="watch-comment-form" onSubmit={submitComment}>
          <div className="watch-comment-form__composer">
            <textarea aria-label="Write a comment" aria-invalid={isCommentTooLong} value={content} onChange={(event) => setContent(event.target.value)} placeholder="Add comment..." />
            <div className="watch-comment-form__actions">
              <div className="watch-comment-form__submit"><span>{content.length}/{MAX_COMMENT_LENGTH}</span><button className="watch-comment-button watch-comment-button--primary" type="submit" disabled={isSubmitting || !content.trim() || isCommentTooLong}>{isSubmitting ? 'Posting...' : 'Submit'}</button></div>
            </div>
            {isCommentTooLong && <p className="watch-comment-form__limit" role="alert">Comment is too long. Please use {MAX_COMMENT_LENGTH} characters or fewer.</p>}
          </div>
        </form>
      ) : (
        <p className="watch-comments__notice">Sign in to join the conversation.</p>
      )}

      {error && <p className="watch-comments__error" role="alert">{error}</p>}
      <div className="watch-section-heading">
        <h2 id="comments-heading">Comments {!isLoading && <span className="watch-comment-count">{comments.length}</span>}</h2>
      </div>
      {isLoading ? <div className="watch-comments__loading" role="status">Loading comments...</div> : comments.length === 0 ? (
        <p className="watch-comments__notice">Be the first to share your thoughts.</p>
      ) : (
        <div className="watch-comment-list">
          {comments.map((comment) => {
            const canManage = viewer?.id === comment.user_id;
            const isEditing = editingId === comment.id;
            const isExpanded = expandedComments.has(comment.id);
            const isLongComment = needsTruncation(comment.content);
            return (
              <article className="watch-comment" key={comment.id}>
                <CommentAvatar username={comment.username} profile={commentProfiles[comment.user_id]} />
                <div className="watch-comment__body">
                  <div className="watch-comment__meta"><strong>{comment.username}</strong><span>•</span><time dateTime={comment.created_at}>{commentDate(comment.created_at)}</time></div>
                  {isEditing ? (
                    <div className="watch-comment__edit">
                      <textarea aria-label="Edit comment" aria-invalid={isEditTooLong} value={editingContent} onChange={(event) => setEditingContent(event.target.value)} />
                      <div className="watch-comment__edit-actions">
                        <button className="watch-comment-button watch-comment-button--primary" type="button" disabled={isEditTooLong} onClick={() => void saveEdit(comment.id)}>Save changes</button>
                        <button className="watch-comment-button watch-comment-button--secondary" type="button" onClick={() => { setEditingId(null); setEditingContent(''); }}>Cancel</button>
                      </div>
                      {isEditTooLong && <p className="watch-comment-form__limit" role="alert">Comment is too long. Please use {MAX_COMMENT_LENGTH} characters or fewer.</p>}
                    </div>
                  ) : <>
                    <p className={isExpanded || !isLongComment ? 'watch-comment__content watch-comment__content--expanded' : 'watch-comment__content'}>{comment.content}</p>
                    {isLongComment && <button className="watch-comment__expand" type="button" aria-expanded={isExpanded} onClick={() => setExpandedComments((current) => {
                      const next = new Set(current);
                      if (next.has(comment.id)) next.delete(comment.id);
                      else next.add(comment.id);
                      return next;
                    })}>{isExpanded ? 'Show less' : 'See more'}</button>}
                  </>}
                </div>
                {canManage && !isEditing && (
                  <div className="watch-comment__menu">
                    {deleteConfirmingId === comment.id ? (
                      <div className="watch-comment__delete-confirm" role="alert">
                        <span>Are you sure you want to delete this comment?</span>
                        <button className="watch-comment-button watch-comment-button--secondary watch-comment-button--compact" type="button" onClick={() => setDeleteConfirmingId(null)}>Cancel</button>
                        <button className="watch-comment-button watch-comment-button--primary watch-comment-button--compact" type="button" onClick={() => void removeComment(comment.id)}>Delete</button>
                      </div>
                    ) : <>
                      <button className="watch-comment-button watch-comment-button--dark watch-comment-button--compact" type="button" onClick={() => { setEditingId(comment.id); setEditingContent(comment.content); }}>Edit</button>
                      <button className="watch-comment-button watch-comment-button--primary watch-comment-button--compact" type="button" onClick={() => setDeleteConfirmingId(comment.id)}>Delete</button>
                    </>}
                  </div>
                )}
              </article>
            );
          })}
        </div>
      )}
      {hasMore && <button className="watch-load-more" type="button" onClick={() => void loadMore()} disabled={isLoadingMore}>{isLoadingMore ? 'Loading...' : 'Load more comments'}</button>}
    </section>
  );
}
