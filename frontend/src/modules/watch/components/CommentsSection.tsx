import { useEffect, useState, type FormEvent } from 'react';
import {
  createComment,
  deleteComment,
  getComments,
  type MovieComment,
  updateComment,
} from '../api';

interface Viewer {
  id: string;
  username: string;
}

interface CommentsSectionProps {
  movieId: string | null;
  viewer: Viewer | null;
}

function commentDate(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? '' : date.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });
}

function initials(username: string): string {
  return username.trim().slice(0, 1).toUpperCase() || '?';
}

export function CommentsSection({ movieId, viewer }: CommentsSectionProps) {
  const [comments, setComments] = useState<MovieComment[]>([]);
  const [hasMore, setHasMore] = useState(false);
  const [isLoading, setIsLoading] = useState(Boolean(movieId));
  const [isLoadingMore, setIsLoadingMore] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [content, setContent] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editingContent, setEditingContent] = useState('');

  useEffect(() => {
    let cancelled = false;
    setComments([]);
    setHasMore(false);
    setError(null);

    if (!movieId) {
      setIsLoading(false);
      return () => { cancelled = true; };
    }

    setIsLoading(true);
    void getComments(movieId)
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
  }, [movieId]);

  if (!movieId) {
    return (
      <section className="watch-comments" aria-labelledby="comments-heading">
        <h2 id="comments-heading">Comments</h2>
        <p className="watch-comments__notice">Comments become available when this title has a Social Service movie ID.</p>
      </section>
    );
  }

  const loadMore = async () => {
    setIsLoadingMore(true);
    try {
      const page = await getComments(movieId, comments.length);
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
    setIsSubmitting(true);
    setError(null);
    try {
      const comment = await createComment({ userId: viewer.id, username: viewer.username, movieId, content: content.trim() });
      setComments((current) => [comment, ...current]);
      setContent('');
    } catch {
      setError('Your comment could not be posted. Please try again.');
    } finally {
      setIsSubmitting(false);
    }
  };

  const saveEdit = async (commentId: string) => {
    if (!editingContent.trim()) return;
    try {
      const updated = await updateComment(commentId, editingContent.trim());
      setComments((current) => current.map((comment) => comment.id === commentId ? updated : comment));
      setEditingId(null);
      setEditingContent('');
    } catch {
      setError('Your edit could not be saved. Please try again.');
    }
  };

  const removeComment = async (commentId: string) => {
    try {
      await deleteComment(commentId);
      setComments((current) => current.filter((comment) => comment.id !== commentId));
    } catch {
      setError('This comment could not be deleted. Please try again.');
    }
  };

  return (
    <section className="watch-comments" aria-labelledby="comments-heading">
      <div className="watch-section-heading">
        <div>
          <span className="watch-section-heading__eyebrow">Community</span>
          <h2 id="comments-heading">Comments</h2>
        </div>
        {!isLoading && <span>{comments.length} {comments.length === 1 ? 'comment' : 'comments'}</span>}
      </div>

      {viewer ? (
        <form className="watch-comment-form" onSubmit={submitComment}>
          <div className="watch-avatar" aria-hidden="true">{initials(viewer.username)}</div>
          <div>
            <textarea value={content} onChange={(event) => setContent(event.target.value)} maxLength={1000} placeholder="Join the conversation..." />
            <div className="watch-comment-form__actions">
              <span>{content.length}/1000</span>
              <button type="submit" disabled={isSubmitting || !content.trim()}>{isSubmitting ? 'Posting...' : 'Post comment'}</button>
            </div>
          </div>
        </form>
      ) : (
        <p className="watch-comments__notice">Sign in to join the conversation.</p>
      )}

      {error && <p className="watch-comments__error" role="alert">{error}</p>}
      {isLoading ? <div className="watch-comments__loading">Loading comments...</div> : comments.length === 0 ? (
        <p className="watch-comments__notice">Be the first to share your thoughts.</p>
      ) : (
        <div className="watch-comment-list">
          {comments.map((comment) => {
            const canManage = viewer?.id === comment.user_id;
            const isEditing = editingId === comment.id;
            return (
              <article className="watch-comment" key={comment.id}>
                <div className="watch-avatar" aria-hidden="true">{initials(comment.username)}</div>
                <div className="watch-comment__body">
                  <div className="watch-comment__meta"><strong>{comment.username}</strong><span>{commentDate(comment.created_at)}</span></div>
                  {isEditing ? (
                    <div className="watch-comment__edit">
                      <textarea value={editingContent} onChange={(event) => setEditingContent(event.target.value)} maxLength={1000} />
                      <button type="button" onClick={() => void saveEdit(comment.id)}>Save</button>
                      <button type="button" onClick={() => setEditingId(null)}>Cancel</button>
                    </div>
                  ) : <p>{comment.content}</p>}
                </div>
                {canManage && !isEditing && (
                  <div className="watch-comment__menu">
                    <button type="button" onClick={() => { setEditingId(comment.id); setEditingContent(comment.content); }}>Edit</button>
                    <button type="button" onClick={() => void removeComment(comment.id)}>Delete</button>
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
