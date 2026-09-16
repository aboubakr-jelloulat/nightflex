import { useState } from 'react';
import type { BrowseMovie } from '../api';

interface MovieCardProps {
  movie: BrowseMovie;
  onPlay: (movie: BrowseMovie) => void;
  isPreparing?: boolean;
}

function movieInitials(title: string): string {
  return title.split(/\s+/).slice(0, 2).map((word) => word[0]).join('').toUpperCase();
}

export function MovieCard({ movie, onPlay, isPreparing = false }: MovieCardProps) {
  const [imageFailed, setImageFailed] = useState(false);
  const showProgress = movie.progressPercentage !== null && movie.progressPercentage > 0;
  const progress = movie.progressPercentage ?? 0;

  return (
    <article className="browse-movie-card">
      <div className="browse-poster">
        {movie.posterUrl && !imageFailed ? (
          <img src={movie.posterUrl} alt={movie.title} onError={() => setImageFailed(true)} />
        ) : (
          <div className="browse-poster__fallback" aria-label={`${movie.title} poster unavailable`}>
            {movieInitials(movie.title)}
          </div>
        )}

        <div className="browse-card-badges">
          {movie.isNew && <span className="browse-badge browse-badge--new">NEW</span>}
          {movie.is4k && <span className="browse-badge browse-badge--4k">4K</span>}
        </div>
        {movie.watched && <span className="browse-watched">✓ Watched</span>}
        {movie.source && <span className="browse-available">Available</span>}
        <div className="browse-play-layer">
          <button
            type="button"
            className="browse-play-button"
            onClick={() => onPlay(movie)}
            disabled={isPreparing}
            aria-label={`Watch ${movie.title}`}
          >
            <span aria-hidden="true">▶</span>
            {isPreparing ? 'Checking...' : 'Watch now'}
          </button>
        </div>
        {showProgress && (
          <div className="browse-progress" aria-label={`${Math.round(progress)}% watched`}>
            <span style={{ width: `${progress}%` }} />
          </div>
        )}
      </div>

      <h3 title={movie.title}>{movie.title}</h3>
      <div className="browse-movie-card__details">
        {movie.year && <span>{movie.year}</span>}
        {movie.rating !== null && <span className="browse-rating">★ {movie.rating.toFixed(1)}</span>}
        {movie.genre && <span>{movie.genre}</span>}
        {showProgress && <span className="browse-progress-label">{Math.round(progress)}%</span>}
      </div>
    </article>
  );
}
