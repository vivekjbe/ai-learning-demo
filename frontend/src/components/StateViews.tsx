import type { FilterFormState } from "../types/api";

export interface PresetOption {
  label: string;
  state: FilterFormState;
}

export const SAMPLE_PRESETS: readonly PresetOption[] = [
  {
    label: "Italian in Koramangala · Medium Budget · Family-friendly",
    state: {
      selectedLocation: "Koramangala",
      customLocation: "",
      budget: "medium",
      cuisines: ["Italian"],
      minRating: 4.0,
      additionalPreferences: "Family-friendly",
      topK: 5,
    },
  },
  {
    label: "South Indian in Indiranagar · Low Budget · Quick service",
    state: {
      selectedLocation: "Indiranagar",
      customLocation: "",
      budget: "low",
      cuisines: ["South Indian"],
      minRating: 3.8,
      additionalPreferences: "Quick service",
      topK: 5,
    },
  },
  {
    label: "Cafe & work-friendly in Koramangala · 4.2+ Rating",
    state: {
      selectedLocation: "Koramangala",
      customLocation: "",
      budget: null,
      cuisines: ["Cafe"],
      minRating: 4.2,
      additionalPreferences: "Cafe & work-friendly",
      topK: 5,
    },
  },
];

interface InitialLandingStateProps {
  onSelectPreset: (preset: PresetOption) => void;
}

export function InitialLandingState({ onSelectPreset }: InitialLandingStateProps) {
  return (
    <div className="flex-1 flex items-center justify-center p-lg lg:p-2xl">
      <section className="w-full max-w-2xl bg-surface border border-border rounded-xl p-2xl shadow-sm flex flex-col items-center text-center gap-xl">
        <div className="w-16 h-16 rounded-full bg-coral-tint border border-coral/20 flex items-center justify-center text-primary">
          <span className="material-symbols-outlined text-display-md" aria-hidden="true">
            explore
          </span>
        </div>

        <div className="flex flex-col gap-sm max-w-lg">
          <h2 className="font-display text-display-md text-text-primary text-balance">
            Discover your next Bangalore dining spot
          </h2>
          <p className="font-body text-body-md text-text-secondary text-pretty">
            Pick your neighborhood, budget, and preferred cuisines in the sidebar, or try a curated
            preset below to get Groq LLM-powered recommendations.
          </p>
        </div>

        <div className="w-full flex flex-col gap-md pt-md border-t border-border">
          <span className="font-label text-label-sm text-text-secondary">
            Try a sample preset query
          </span>
          <div className="flex flex-wrap justify-center gap-sm">
            {SAMPLE_PRESETS.map((preset) => (
              <button
                key={preset.label}
                type="button"
                onClick={() => onSelectPreset(preset)}
                className="inline-flex items-center gap-xs px-md py-sm rounded-full bg-surface border border-border hover:border-coral hover:bg-coral-tint text-text-primary transition-colors duration-state-change"
              >
                <span
                  className="material-symbols-outlined text-label-md text-primary"
                  aria-hidden="true"
                >
                  bolt
                </span>
                <span className="font-label text-label-sm">{preset.label}</span>
              </button>
            ))}
          </div>
        </div>
      </section>
    </div>
  );
}

export function LoadingSkeletonState() {
  return (
    <div className="flex flex-col gap-lg" aria-busy="true" aria-label="Loading recommendations">
      <div className="h-24 rounded-xl bg-surface border border-border p-lg animate-pulse">
        <div className="h-4 w-40 rounded bg-surface-subtle mb-sm" />
        <div className="h-3 w-full rounded bg-surface-subtle" />
      </div>
      {[1, 2, 3].map((idx) => (
        <div
          key={idx}
          className="rounded-xl bg-surface border border-border p-xl animate-pulse flex flex-col gap-lg"
        >
          <div className="flex justify-between gap-md">
            <div className="flex gap-md items-center">
              <div className="h-7 w-9 rounded-sm bg-surface-subtle" />
              <div className="flex flex-col gap-xs">
                <div className="h-5 w-48 rounded bg-surface-subtle" />
                <div className="h-3 w-32 rounded bg-surface-subtle" />
              </div>
            </div>
            <div className="h-7 w-28 rounded-sm bg-surface-subtle" />
          </div>
          <div className="flex gap-sm">
            <div className="h-6 w-20 rounded-sm bg-surface-subtle" />
            <div className="h-6 w-24 rounded-sm bg-surface-subtle" />
            <div className="h-6 w-36 rounded-sm bg-surface-subtle" />
          </div>
          <div className="h-16 w-full rounded bg-canvas border border-border" />
        </div>
      ))}
    </div>
  );
}

interface EmptyResultsStateProps {
  message: string | null;
  onReset: () => void;
}

export function EmptyResultsState({ message, onReset }: EmptyResultsStateProps) {
  return (
    <section className="bg-surface border border-border rounded-xl p-2xl shadow-sm flex flex-col items-center text-center gap-lg">
      <div className="w-14 h-14 rounded-full bg-surface-subtle flex items-center justify-center text-text-secondary">
        <span className="material-symbols-outlined text-headline-lg" aria-hidden="true">
          search_off
        </span>
      </div>
      <div className="flex flex-col gap-xs max-w-md">
        <h3 className="font-headline text-headline-md text-text-primary">
          No matching restaurants found
        </h3>
        <p className="font-body text-body-md text-text-secondary text-pretty">
          {message ??
            "Try selecting Any Bangalore locality, clearing specific cuisine tags, or lowering the minimum rating slider."}
        </p>
      </div>
      <button
        type="button"
        onClick={onReset}
        className="inline-flex items-center gap-xs px-lg py-sm rounded bg-primary hover:bg-coral-hover text-on-primary font-label text-label-md transition-colors duration-state-change"
      >
        <span className="material-symbols-outlined text-title-md" aria-hidden="true">
          restart_alt
        </span>
        <span>Reset Filters</span>
      </button>
    </section>
  );
}

interface ErrorBannerStateProps {
  message: string;
  onRetry: () => void;
}

export function ErrorBannerState({ message, onRetry }: ErrorBannerStateProps) {
  return (
    <section
      role="alert"
      className="bg-error-red-bg border border-error-red-border rounded-xl p-xl flex flex-col sm:flex-row sm:items-center justify-between gap-lg"
    >
      <div className="flex items-start gap-md">
        <span
          className="material-symbols-outlined text-headline-md text-error-red shrink-0"
          aria-hidden="true"
        >
          error
        </span>
        <div className="flex flex-col gap-xs">
          <h3 className="font-title text-title-sm text-error-red">Unable to load recommendations</h3>
          <p className="font-body text-body-sm text-error-red/90">{message}</p>
        </div>
      </div>
      <button
        type="button"
        onClick={onRetry}
        className="inline-flex items-center justify-center gap-xs px-md py-sm rounded bg-surface border border-error-red-border hover:bg-surface-subtle text-error-red font-label text-label-md shrink-0 transition-colors duration-state-change"
      >
        <span className="material-symbols-outlined text-title-md" aria-hidden="true">
          refresh
        </span>
        <span>Retry Request</span>
      </button>
    </section>
  );
}
