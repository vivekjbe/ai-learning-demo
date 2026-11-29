interface StatusBannersProps {
  relaxedConstraints: string[];
  usedFallback: boolean;
  summary: string | null;
  totalMatched: number;
}

const CONSTRAINT_LABELS: Record<string, string> = {
  budget: "budget range",
  min_rating: "minimum rating",
  location: "locality radius",
};

export function StatusBanners({
  relaxedConstraints,
  usedFallback,
  summary,
  totalMatched,
}: StatusBannersProps) {
  const formattedConstraints = relaxedConstraints
    .map((key) => CONSTRAINT_LABELS[key] ?? key)
    .join(", ");

  return (
    <div className="flex flex-col gap-md">
      {relaxedConstraints.length > 0 && (
        <div
          role="status"
          aria-label="Filter relaxation notice"
          className="bg-warning-amber-bg border border-warning-amber-accent/30 rounded-xl p-lg flex flex-col gap-xs"
        >
          <div className="flex items-center gap-sm">
            <span
              className="material-symbols-outlined text-title-md text-warning-amber shrink-0"
              aria-hidden="true"
            >
              tune
            </span>
            <h3 className="font-title text-title-sm text-warning-amber">
              Filters broadened for better matches
            </h3>
          </div>
          <p className="font-body text-body-sm text-warning-amber text-pretty">
            Strict filters returned too few restaurants, so we automatically broadened:{" "}
            <strong className="font-semibold">{formattedConstraints}</strong>.
          </p>
        </div>
      )}

      {usedFallback && (
        <div
          role="status"
          aria-label="Deterministic ranking notice"
          className="bg-surface-subtle border border-border rounded-xl px-lg py-md flex items-center gap-md"
        >
          <span
            className="material-symbols-outlined text-title-md text-text-secondary shrink-0"
            aria-hidden="true"
          >
            info
          </span>
          <p className="font-body text-body-sm text-text-secondary">
            Deterministic ranking used — results are ordered by Bayesian rating score and verified
            vote count.
          </p>
        </div>
      )}

      {summary && (
        <div
          role="region"
          aria-label="AI Summary"
          className="bg-ai-tint border border-ai-border rounded-xl p-lg flex flex-col gap-xs"
        >
          <div className="flex flex-wrap items-center gap-sm">
            <span
              className="material-symbols-outlined text-title-md text-ai-accent shrink-0"
              aria-hidden="true"
            >
              auto_awesome
            </span>
            <h3 className="font-title text-title-sm text-text-primary">AI Dining Summary</h3>
            <span className="px-sm py-xs rounded-full bg-surface border border-ai-border text-ai-accent font-label text-label-sm tabular-nums">
              {totalMatched.toLocaleString()} candidates matched
            </span>
          </div>
          <p className="font-body text-body-md text-text-secondary text-pretty">{summary}</p>
        </div>
      )}
    </div>
  );
}
