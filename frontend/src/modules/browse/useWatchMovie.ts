import { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../../hooks/auth/useAuth';
import { startStreaming } from '../watch/api';
import type { BrowseMovie } from './api';

type Notice = { title: string; description: string; returnFocusTo: HTMLElement | null };

export function useWatchMovie() {
  const navigate = useNavigate();
  const { isAuthenticated } = useAuth();
  const [preparingMovieId, setPreparingMovieId] = useState<string | null>(null);
  const [notice, setNotice] = useState<Notice | null>(null);

  async function play(movie: BrowseMovie) {
    if (!isAuthenticated) {
      navigate('/login');
      return;
    }

    const returnFocusTo = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    setPreparingMovieId(movie.id);
    try {
      const job = await startStreaming(movie);
      if (!job.job_id) {
        setNotice({ title: 'No torrent available yet', description: `“${movie.title}” does not have a playable torrent at the moment.`, returnFocusTo });
        return;
      }
      const id = movie.tmdbId!;
      sessionStorage.setItem(`nightflex:watch-movie:${id}`, JSON.stringify(movie));
      navigate(`/watch/${encodeURIComponent(id)}`, { state: { movie, jobId: job.job_id } });
    } catch {
      setNotice({ title: 'Availability check failed', description: 'We could not check this title right now. Please try again shortly.', returnFocusTo });
    } finally {
      setPreparingMovieId(null);
    }
  }

  const dialogProps = {
    open: Boolean(notice),
    title: notice?.title ?? '',
    description: notice?.description ?? '',
    returnFocusTo: notice?.returnFocusTo,
    onClose: () => setNotice(null),
    onBrowse: () => {
      setNotice(null);
      navigate('/browse');
    },
  };
  return { play, preparingMovieId, dialogProps };
}
