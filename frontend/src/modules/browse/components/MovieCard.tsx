import { useState } from 'react';
import type { BrowseMovie } from '../api';

interface MovieCardProps {
  movie: BrowseMovie;
  onPlay: (movie: BrowseMovie) => void;
  isPreparing?: boolean;
  showProgress?: boolean;
}

function movieInitials(title: string): string {
  return title.split(/\s+/).slice(0, 2).map((word) => word[0]).join('').toUpperCase();
}


/*
  this component is used to display a movie card in the browse view. It shows the movie poster, title, year, and a play button. 
  If the poster fails to load, it displays the fallback the first two letters of the movie title. 
  The play button calls the onPlay callback when clicked.
  displays a progress bar if showProgress is true and the movie has a progressPercentage.
*/
export function MovieCard({ movie, onPlay, isPreparing = false, showProgress = false }: MovieCardProps) {
  const [imageFailed, setImageFailed] = useState(false);

  return (
    <article className="browse-movie-card">
      <div className={showProgress ? 'browse-poster browse-poster--progress' : 'browse-poster'}>
        {movie.posterUrl && !imageFailed ? (
          <img src={movie.posterUrl} alt={movie.title} onError={() => setImageFailed(true)} />
        ) : (
          <div className="browse-poster__fallback" aria-label={`${movie.title} poster unavailable`}>
            {movieInitials(movie.title)}
          </div>
        )}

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

        {showProgress && movie.progressPercentage !== null && (
          <div className="browse-watch-progress" aria-label={`${Math.round(movie.progressPercentage)} percent watched`}>
            <span>{Math.round(movie.progressPercentage)}%</span>
            <div aria-hidden="true"><i style={{ width: `${Math.max(0, Math.min(100, movie.progressPercentage))}%` }} /></div>
          </div>
        )}
      </div>

      <h3 title={movie.title}>{movie.title}</h3>
      <div className="browse-movie-card__details">
        {movie.year && <span>{movie.year}</span>}
      </div>
    </article>
  );
}
