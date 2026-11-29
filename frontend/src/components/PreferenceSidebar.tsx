import { useMemo, useState, type FormEvent } from "react";
import type { BudgetTier, FilterFormState, FilterMetadata } from "../types/api";

interface PreferenceSidebarProps {
  metadata: FilterMetadata | null;
  form: FilterFormState;
  isLoading: boolean;
  isOpenMobile: boolean;
  onChange: (next: FilterFormState) => void;
  onReset: () => void;
  onSubmit: () => void;
}

const BUDGET_OPTIONS: ReadonlyArray<{ value: BudgetTier | null; label: string }> = [
  { value: null, label: "Any" },
  { value: "low", label: "Low ≤ ₹500" },
  { value: "medium", label: "Medium ₹501–₹1,200" },
  { value: "high", label: "High > ₹1,200" },
];

const QUICK_PREFERENCE_CHIPS = [
  "Family-friendly",
  "Quick service",
  "Table booking",
  "Cafe & work-friendly",
] as const;

export function PreferenceSidebar({
  metadata,
  form,
  isLoading,
  isOpenMobile,
  onChange,
  onReset,
  onSubmit,
}: PreferenceSidebarProps) {
  const [cuisineSearch, setCuisineSearch] = useState("");
  const [cuisineDropdownOpen, setCuisineDropdownOpen] = useState(false);

  const matchingCuisines = useMemo(() => {
    const all = metadata?.cuisines ?? [];
    const term = cuisineSearch.trim().toLowerCase();
    const unselected = all.filter((c) => !form.cuisines.includes(c));
    if (!term) {
      return unselected.slice(0, 12);
    }
    return unselected.filter((c) => c.toLowerCase().includes(term)).slice(0, 12);
  }, [metadata?.cuisines, cuisineSearch, form.cuisines]);

  const handleFormSubmit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    onSubmit();
  };

  const addCuisine = (cuisine: string) => {
    if (!form.cuisines.includes(cuisine)) {
      onChange({ ...form, cuisines: [...form.cuisines, cuisine] });
    }
    setCuisineSearch("");
    setCuisineDropdownOpen(false);
  };

  const removeCuisine = (cuisine: string) => {
    onChange({
      ...form,
      cuisines: form.cuisines.filter((item) => item !== cuisine),
    });
  };

  const toggleQuickPreference = (chip: string) => {
    const current = form.additionalPreferences.trim();
    const parts = current
      ? current
          .split(",")
          .map((p) => p.trim())
          .filter(Boolean)
      : [];
    const existsIndex = parts.findIndex((p) => p.toLowerCase() === chip.toLowerCase());
    if (existsIndex >= 0) {
      parts.splice(existsIndex, 1);
    } else {
      parts.push(chip);
    }
    onChange({ ...form, additionalPreferences: parts.join(", ") });
  };

  const isChipActive = (chip: string) =>
    form.additionalPreferences.toLowerCase().includes(chip.toLowerCase());

  return (
    <aside
      id="preference-sidebar"
      className={`${
        isOpenMobile ? "block" : "hidden"
      } lg:block bg-surface border-b lg:border-b-0 lg:border-r border-border p-xl`}
    >
      <form onSubmit={handleFormSubmit} className="flex flex-col gap-xl">
        <div className="flex items-center justify-between">
          <h2 className="font-title text-title-md text-text-primary">Dining Preferences</h2>
          <button
            type="button"
            onClick={onReset}
            className="font-label text-label-sm text-primary hover:underline"
          >
            Clear all
          </button>
        </div>

        {/* LocationSelector */}
        <div className="flex flex-col gap-sm">
          <label className="flex flex-col gap-xs">
            <span className="font-label text-label-md text-text-primary">Bangalore Locality</span>
            <div className="relative flex items-center">
              <span
                className="material-symbols-outlined text-title-md text-text-secondary absolute left-3 pointer-events-none"
                aria-hidden="true"
              >
                location_on
              </span>
              <select
                value={form.selectedLocation}
                onChange={(e) => onChange({ ...form, selectedLocation: e.target.value })}
                className="w-full rounded border border-border bg-surface pl-10 pr-lg py-sm text-body-md text-text-primary focus:border-primary focus:ring-1 focus:ring-primary"
              >
                <option value="">Any Bangalore locality</option>
                {(metadata?.locations ?? []).map((loc) => (
                  <option key={loc} value={loc}>
                    {loc}
                  </option>
                ))}
              </select>
            </div>
          </label>
          <input
            type="text"
            value={form.customLocation}
            onChange={(e) => onChange({ ...form, customLocation: e.target.value })}
            placeholder="Or type a locality..."
            aria-label="Custom locality override"
            className="w-full rounded border border-border bg-canvas px-md py-sm text-body-sm text-text-primary placeholder:text-text-secondary focus:border-primary focus:ring-1 focus:ring-primary"
          />
        </div>

        {/* BudgetSegmentedControl */}
        <div className="flex flex-col gap-sm">
          <span className="font-label text-label-md text-text-primary">Budget for Two</span>
          <div className="flex flex-wrap gap-sm" role="group" aria-label="Budget range">
            {BUDGET_OPTIONS.map((option) => {
              const selected = form.budget === option.value;
              return (
                <button
                  key={option.label}
                  type="button"
                  aria-pressed={selected}
                  onClick={() => onChange({ ...form, budget: option.value })}
                  className={`px-md py-sm rounded border font-label text-label-sm tabular-nums transition-colors duration-state-change ${
                    selected
                      ? "border-coral bg-coral-tint text-primary"
                      : "border-border bg-surface hover:bg-surface-subtle text-text-secondary"
                  }`}
                >
                  {option.label}
                </button>
              );
            })}
          </div>
        </div>

        {/* CuisineMultiSelect */}
        <div className="flex flex-col gap-sm">
          <span className="font-label text-label-md text-text-primary">Cuisines</span>
          <div className="relative">
            <div className="relative flex items-center">
              <span
                className="material-symbols-outlined text-title-md text-text-secondary absolute left-3 pointer-events-none"
                aria-hidden="true"
              >
                search
              </span>
              <input
                type="text"
                value={cuisineSearch}
                onFocus={() => setCuisineDropdownOpen(true)}
                onBlur={() => setTimeout(() => setCuisineDropdownOpen(false), 150)}
                onChange={(e) => {
                  setCuisineSearch(e.target.value);
                  setCuisineDropdownOpen(true);
                }}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && matchingCuisines.length > 0 && cuisineSearch.trim()) {
                    e.preventDefault();
                    addCuisine(matchingCuisines[0]);
                  }
                }}
                placeholder="Search cuisines (e.g., Italian, Cafe)..."
                aria-label="Search cuisines"
                className="w-full rounded border border-border bg-surface pl-10 pr-md py-sm text-body-sm text-text-primary placeholder:text-text-secondary focus:border-primary focus:ring-1 focus:ring-primary"
              />
            </div>

            {cuisineDropdownOpen && matchingCuisines.length > 0 && (
              <ul
                role="listbox"
                aria-label="Cuisine suggestions"
                className="absolute z-20 mt-xs w-full max-h-48 overflow-y-auto rounded-lg border border-border bg-surface shadow-md py-xs"
              >
                {matchingCuisines.map((cuisine) => (
                  <li key={cuisine}>
                    <button
                      type="button"
                      onMouseDown={(e) => {
                        e.preventDefault();
                        addCuisine(cuisine);
                      }}
                      className="w-full text-left px-md py-sm text-body-sm text-text-primary hover:bg-coral-tint hover:text-primary transition-colors duration-state-change"
                    >
                      {cuisine}
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>

          {form.cuisines.length > 0 && (
            <div className="flex flex-wrap gap-sm">
              {form.cuisines.map((cuisine) => (
                <span
                  key={cuisine}
                  className="inline-flex items-center gap-xs px-sm py-xs rounded-sm bg-coral-tint border border-coral/30 text-primary"
                >
                  <span className="font-label text-label-sm">{cuisine}</span>
                  <button
                    type="button"
                    onClick={() => removeCuisine(cuisine)}
                    aria-label={`Remove ${cuisine}`}
                    className="inline-flex items-center justify-center rounded-full hover:bg-coral/10 text-primary"
                  >
                    <span className="material-symbols-outlined text-label-md" aria-hidden="true">
                      close
                    </span>
                  </button>
                </span>
              ))}
            </div>
          )}
        </div>

        {/* MinRatingSlider */}
        <div className="flex flex-col gap-sm">
          <div className="flex items-center justify-between">
            <label htmlFor="min-rating-range" className="font-label text-label-md text-text-primary">
              Minimum Rating
            </label>
            <span
              className={`px-sm py-xs rounded-sm font-mono text-mono-sm tabular-nums ${
                form.minRating > 0
                  ? "bg-rating-green-bg text-rating-green"
                  : "bg-surface-subtle text-text-secondary"
              }`}
            >
              {form.minRating.toFixed(1)}+
            </span>
          </div>
          <input
            id="min-rating-range"
            type="range"
            min={0}
            max={5}
            step={0.1}
            value={form.minRating}
            onChange={(e) => onChange({ ...form, minRating: parseFloat(e.target.value) })}
            className="w-full accent-primary cursor-pointer"
          />
          <div className="flex justify-between text-label-sm text-text-secondary tabular-nums">
            <span>0.0</span>
            <span>2.5</span>
            <span>5.0</span>
          </div>
        </div>

        {/* AdditionalPreferencesInput */}
        <div className="flex flex-col gap-sm">
          <label className="flex flex-col gap-xs">
            <span className="font-label text-label-md text-text-primary">
              Additional Preferences
            </span>
            <input
              type="text"
              value={form.additionalPreferences}
              onChange={(e) => onChange({ ...form, additionalPreferences: e.target.value })}
              placeholder="e.g., rooftop seating, quiet ambience..."
              className="w-full rounded border border-border bg-surface px-md py-sm text-body-sm text-text-primary placeholder:text-text-secondary focus:border-primary focus:ring-1 focus:ring-primary"
            />
          </label>
          <div className="flex flex-wrap gap-xs">
            {QUICK_PREFERENCE_CHIPS.map((chip) => {
              const active = isChipActive(chip);
              return (
                <button
                  key={chip}
                  type="button"
                  aria-pressed={active}
                  onClick={() => toggleQuickPreference(chip)}
                  className={`inline-flex items-center px-md py-xs rounded-full border font-label text-label-sm transition-colors duration-state-change ${
                    active
                      ? "bg-coral-tint border-coral text-primary"
                      : "bg-surface border-border hover:bg-surface-subtle text-text-secondary"
                  }`}
                >
                  {chip}
                </button>
              );
            })}
          </div>
        </div>

        {/* TopKStepper */}
        <div className="flex items-center justify-between pt-sm border-t border-border gap-sm">
          <span className="font-label text-label-md text-text-primary">Top K Results</span>
          <div className="inline-flex items-center gap-sm">
            <button
              type="button"
              onClick={() => onChange({ ...form, topK: Math.max(1, form.topK - 1) })}
              disabled={form.topK <= 1}
              aria-label="Decrease recommendation count"
              className="inline-flex items-center justify-center w-8 h-8 rounded bg-surface border border-border hover:bg-surface-subtle disabled:opacity-40 text-text-primary transition-colors duration-state-change"
            >
              <span className="material-symbols-outlined text-title-md" aria-hidden="true">
                remove
              </span>
            </button>
            <span className="w-6 text-center font-mono text-mono-sm text-text-primary tabular-nums">
              {form.topK}
            </span>
            <button
              type="button"
              onClick={() => onChange({ ...form, topK: Math.min(10, form.topK + 1) })}
              disabled={form.topK >= 10}
              aria-label="Increase recommendation count"
              className="inline-flex items-center justify-center w-8 h-8 rounded bg-surface border border-border hover:bg-surface-subtle disabled:opacity-40 text-text-primary transition-colors duration-state-change"
            >
              <span className="material-symbols-outlined text-title-md" aria-hidden="true">
                add
              </span>
            </button>
          </div>
        </div>

        {/* PrimaryActionButton */}
        <button
          type="submit"
          disabled={isLoading}
          className="w-full inline-flex items-center justify-center gap-sm px-lg py-md rounded bg-primary hover:bg-coral-hover disabled:opacity-60 text-on-primary transition-colors duration-state-change ease-state-change focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2"
        >
          <span
            className={`material-symbols-outlined text-title-md ${isLoading ? "animate-spin" : ""}`}
            aria-hidden="true"
          >
            {isLoading ? "progress_activity" : "auto_awesome"}
          </span>
          <span className="font-label text-label-lg">
            {isLoading ? "Finding Matches..." : "Get Recommendations"}
          </span>
        </button>
      </form>
    </aside>
  );
}
