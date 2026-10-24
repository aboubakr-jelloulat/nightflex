import { sanitizeSearchInput } from '../../../lib/validation';

interface SearchBarProps {
  value: string;
  onChange: (value: string) => void;
  onSubmit: () => void;
}

export function SearchBar({ value, onChange, onSubmit }: SearchBarProps) {
  return (
    <form
      className="browse-search"
      onSubmit={(event) => {
        event.preventDefault();
        onSubmit();
      }}
    >
      <label className="browse-search__label" htmlFor="movie-search">Find a movie</label>
      <div className="browse-search__field">
        <svg aria-hidden="true" viewBox="0 0 24 24" className="browse-search__icon">
          <circle cx="11" cy="11" r="6.5" />
          <path d="m16 16 4.25 4.25" />
        </svg>
        <input
          id="movie-search"
          type="text"
          value={value}
          onChange={(event) => onChange(sanitizeSearchInput(event.target.value))}
          placeholder="Search by title..."
          aria-describedby="movie-search-hint"
          maxLength={100}
          autoComplete="off"
          autoCorrect="off"
          autoCapitalize="none"
          inputMode="search"
          spellCheck={false}
        />
        {value && <button className="browse-search__clear" type="button" onClick={() => onChange('')} aria-label="Clear search">×</button>}
        <button type="submit" disabled={!value.trim()}>Search</button>
      </div>
      <span id="movie-search-hint" className="browse-visually-hidden">Search the torrent index by movie title.</span>
    </form>
  );
}
