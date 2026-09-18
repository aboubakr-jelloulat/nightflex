import type { BrowseFilter } from '../api';

interface FilterTabsProps {
  activeFilter: BrowseFilter;
  onChange: (filter: BrowseFilter) => void;
}

const filters: Array<{ id: BrowseFilter; label: string }> = [
  { id: 'trending', label: 'Trending Now' },
  { id: 'popular', label: 'Most Popular' },
  { id: 'topRated', label: 'Top Rated' },
  { id: 'watched', label: 'Watched' },
  { id: 'continue', label: 'Continue Watching' },
  { id: 'saved', label: 'Saved' },
];

export function FilterTabs({ activeFilter, onChange }: FilterTabsProps) {
  return (
    <div className="browse-tabs" role="tablist" aria-label="Browse filters">
      {filters.map((filter) => (
        <button
          key={filter.id}
          type="button"
          role="tab"
          aria-selected={filter.id === activeFilter}
          className={filter.id === activeFilter ? 'browse-tab browse-tab--active' : 'browse-tab'}
          onClick={() => onChange(filter.id)}
        >
          {filter.label}
        </button>
      ))}
    </div>
  );
}
