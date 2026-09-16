interface SearchBarProps {
  value: string;
  onChange: (value: string) => void;
}

export function SearchBar({ value, onChange }: SearchBarProps) {
  return (
    <label className="browse-search">
      <svg aria-hidden="true" viewBox="0 0 24 24" className="browse-search__icon">
        <circle cx="11" cy="11" r="6.5" />
        <path d="m16 16 4.25 4.25" />
      </svg>
      <span className="browse-visually-hidden">Search the library</span>
      <input
        type="search"
        value={value}
        onChange={(event) => onChange(event.target.value)}
        placeholder="Search by title or genre..."
      />
    </label>
  );
}
