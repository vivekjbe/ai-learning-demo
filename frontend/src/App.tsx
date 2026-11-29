import { useCallback, useEffect, useState } from "react";
import { ApiError, fetchFilterMetadata, fetchHealth, fetchRecommendations } from "./api/client";
import { PreferenceSidebar } from "./components/PreferenceSidebar";
import { RestaurantCard } from "./components/RestaurantCard";
import {
  EmptyResultsState,
  ErrorBannerState,
  InitialLandingState,
  LoadingSkeletonState,
  type PresetOption,
} from "./components/StateViews";
import { StatusBanners } from "./components/StatusBanners";
import { TopNavHeader } from "./components/TopNavHeader";
import type {
  FilterFormState,
  FilterMetadata,
  HealthResponse,
  RecommendationResponse,
  UserPreferencesPayload,
} from "./types/api";

const DEFAULT_FORM_STATE: FilterFormState = {
  selectedLocation: "",
  customLocation: "",
  budget: null,
  cuisines: [],
  minRating: 0.0,
  additionalPreferences: "",
  topK: 5,
};

function toRequestPayload(form: FilterFormState): UserPreferencesPayload {
  const custom = form.customLocation.trim();
  const location = custom || form.selectedLocation.trim() || null;
  return {
    location,
    budget: form.budget,
    cuisine: form.cuisines.length > 0 ? form.cuisines : null,
    min_rating: Number(form.minRating.toFixed(1)),
    additional_preferences: form.additionalPreferences.trim() || null,
    top_k: form.topK,
  };
}

export function App() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [healthError, setHealthError] = useState(false);
  const [metadata, setMetadata] = useState<FilterMetadata | null>(null);

  const [form, setForm] = useState<FilterFormState>(DEFAULT_FORM_STATE);
  const [mobileFiltersOpen, setMobileFiltersOpen] = useState(false);

  const [isLoading, setIsLoading] = useState(false);
  const [requestError, setRequestError] = useState<string | null>(null);
  const [response, setResponse] = useState<RecommendationResponse | null>(null);
  const [activeLocationLabel, setActiveLocationLabel] = useState<string>("Bangalore");

  const loadInitialBackendState = useCallback(async () => {
    try {
      const healthData = await fetchHealth();
      setHealth(healthData);
      setHealthError(false);
      if (healthData.dataset_ready) {
        const metaData = await fetchFilterMetadata();
        setMetadata(metaData);
      }
    } catch {
      setHealthError(true);
    }
  }, []);

  useEffect(() => {
    void loadInitialBackendState();
  }, [loadInitialBackendState]);

  const executeRecommendationQuery = useCallback(async (targetForm: FilterFormState) => {
    const payload = toRequestPayload(targetForm);
    setActiveLocationLabel(payload.location ?? "Bangalore");
    setIsLoading(true);
    setRequestError(null);
    setMobileFiltersOpen(false);

    try {
      const data = await fetchRecommendations(payload);
      setResponse(data);
    } catch (err) {
      if (err instanceof ApiError) {
        setRequestError(err.message);
      } else {
        setRequestError("Unexpected error fetching recommendations.");
      }
    } finally {
      setIsLoading(false);
    }
  }, []);

  const handleReset = () => {
    setForm(DEFAULT_FORM_STATE);
    setResponse(null);
    setRequestError(null);
  };

  const handlePresetSelect = (preset: PresetOption) => {
    setForm(preset.state);
    void executeRecommendationQuery(preset.state);
  };

  const handleRetry = () => {
    void loadInitialBackendState();
    void executeRecommendationQuery(form);
  };

  return (
    <div className="min-h-screen flex flex-col bg-canvas">
      <TopNavHeader
        health={health}
        healthError={healthError}
        mobileFiltersOpen={mobileFiltersOpen}
        onToggleMobileFilters={() => setMobileFiltersOpen((prev) => !prev)}
      />

      <div className="flex-1 max-w-7xl w-full mx-auto lg:grid lg:grid-cols-[340px_1fr]">
        <PreferenceSidebar
          metadata={metadata}
          form={form}
          isLoading={isLoading}
          isOpenMobile={mobileFiltersOpen}
          onChange={setForm}
          onReset={handleReset}
          onSubmit={() => void executeRecommendationQuery(form)}
        />

        {!isLoading && !requestError && response === null ? (
          <InitialLandingState onSelectPreset={handlePresetSelect} />
        ) : (
          <main className="p-lg lg:p-2xl flex flex-col gap-xl max-w-4xl w-full">
            {isLoading && <LoadingSkeletonState />}

            {!isLoading && requestError && (
              <ErrorBannerState message={requestError} onRetry={handleRetry} />
            )}

            {!isLoading && !requestError && response && (
              <>
                <section className="flex flex-col gap-md" aria-label="Recommendation summary">
                  <div className="flex flex-wrap items-baseline justify-between gap-sm">
                    <h2 className="font-headline text-headline-lg text-text-primary">
                      Top Picks for {activeLocationLabel}
                    </h2>
                    <span className="font-body text-body-sm text-text-secondary tabular-nums">
                      Showing {response.recommendations.length} of{" "}
                      {response.total_candidates_matched.toLocaleString()} matched restaurants
                    </span>
                  </div>

                  <StatusBanners
                    relaxedConstraints={response.relaxed_constraints}
                    usedFallback={response.used_fallback}
                    summary={response.summary}
                    totalMatched={response.total_candidates_matched}
                  />
                </section>

                {response.recommendations.length === 0 ? (
                  <EmptyResultsState message={response.message} onReset={handleReset} />
                ) : (
                  <section className="flex flex-col gap-lg" aria-label="Recommended restaurants">
                    {response.recommendations.map((item) => (
                      <RestaurantCard key={item.restaurant_id} item={item} />
                    ))}
                  </section>
                )}
              </>
            )}
          </main>
        )}
      </div>
    </div>
  );
}

export default App;
