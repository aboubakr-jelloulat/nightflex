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
      <svg aria-hidden="true" viewBox="0 0 24 24" className="browse-search__icon">
        <circle cx="11" cy="11" r="6.5" />
        <path d="m16 16 4.25 4.25" />
      </svg>
      <input
        type="search"
        value={value}
        onChange={(event) => onChange(event.target.value)}
        placeholder="Search the torrent index..."
        aria-label="Search the torrent index"
        maxLength={100}
      />
      <button type="submit" disabled={!value.trim()}>Search</button>
    </form>
  );
}
