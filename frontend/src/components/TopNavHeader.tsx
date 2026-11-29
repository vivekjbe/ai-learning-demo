import type { HealthResponse } from "../types/api";

interface TopNavHeaderProps {
  health: HealthResponse | null;
  healthError: boolean;
  onToggleMobileFilters: () => void;
  mobileFiltersOpen: boolean;
}

export function TopNavHeader({
  health,
  healthError,
  onToggleMobileFilters,
  mobileFiltersOpen,
}: TopNavHeaderProps) {
  const isReady = health?.dataset_ready === true;

  return (
    <header className="sticky top-0 z-30 bg-surface border-b border-border">
      <div className="max-w-7xl mx-auto px-lg lg:px-xl py-md flex flex-wrap items-center justify-between gap-md">
        <div className="flex items-center gap-md">
          <div className="w-10 h-10 rounded-xl bg-primary flex items-center justify-center text-on-primary shrink-0">
            <span className="material-symbols-outlined text-headline-md" aria-hidden="true">
              restaurant
            </span>
          </div>
          <div className="flex flex-col">
            <h1 className="font-headline text-headline-md text-text-primary">
              AI Restaurant Recommender
            </h1>
            <p className="font-body text-body-sm text-text-secondary">
              Personalized Zomato-inspired dining powered by Groq LLM
            </p>
          </div>
        </div>

        <div className="flex items-center gap-md">
          <button
            type="button"
            onClick={onToggleMobileFilters}
            aria-expanded={mobileFiltersOpen}
            aria-label="Toggle dining filters"
            className="lg:hidden inline-flex items-center gap-xs px-md py-sm rounded bg-surface border border-border text-text-primary hover:bg-surface-subtle transition-colors duration-state-change ease-state-change"
          >
            <span className="material-symbols-outlined text-title-md" aria-hidden="true">
              tune
            </span>
            <span className="font-label text-label-md">Filters</span>
          </button>

          {healthError ? (
            <div className="inline-flex items-center gap-sm px-md py-xs rounded-full bg-error-red-bg border border-error-red-border">
              <span className="w-2 h-2 rounded-full bg-error-red" aria-hidden="true" />
              <span className="font-label text-label-sm text-error-red">API Offline</span>
            </div>
          ) : isReady ? (
            <div className="inline-flex items-center gap-sm px-md py-xs rounded-full bg-rating-green-bg border border-rating-green-accent/20">
              <span className="w-2 h-2 rounded-full bg-rating-green-accent" aria-hidden="true" />
              <span className="font-label text-label-sm text-rating-green tabular-nums">
                {health.total_restaurants.toLocaleString()} Restaurants Indexed
              </span>
            </div>
          ) : (
            <div className="inline-flex items-center gap-sm px-md py-xs rounded-full bg-warning-amber-bg border border-warning-amber-accent/30">
              <span className="w-2 h-2 rounded-full bg-warning-amber-accent" aria-hidden="true" />
              <span className="font-label text-label-sm text-warning-amber">
                {health ? "Dataset Not Built" : "Connecting..."}
              </span>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
