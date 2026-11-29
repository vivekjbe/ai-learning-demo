import type { RecommendationItem } from "../types/api";

interface RestaurantCardProps {
  item: RecommendationItem;
}

export function RestaurantCard({ item }: RestaurantCardProps) {
  const cuisineTags = item.cuisine
    .split(",")
    .map((tag) => tag.trim())
    .filter(Boolean);

  return (
    <article className="bg-surface border border-border rounded-xl p-xl shadow-sm hover:shadow-md transition-shadow duration-state-change ease-state-change flex flex-col gap-lg">
      <header className="flex flex-wrap items-start justify-between gap-md">
        <div className="flex items-start gap-md min-w-0">
          <span className="inline-flex items-center justify-center px-sm py-xs rounded-sm bg-coral-tint text-primary font-mono text-mono-sm tabular-nums shrink-0">
            #{item.rank}
          </span>
          <div className="flex flex-col gap-xs min-w-0">
            <h3 className="font-headline text-headline-md text-text-primary">
              {item.restaurant_name}
            </h3>
            <p className="font-body text-body-sm text-text-secondary inline-flex items-center gap-xs">
              <span
                className="material-symbols-outlined text-label-md text-text-secondary shrink-0"
                aria-hidden="true"
              >
                location_on
              </span>
              <span>{item.location}</span>
            </p>
          </div>
        </div>

        {item.rating !== null ? (
          <div className="inline-flex items-center gap-xs px-sm py-xs rounded-sm bg-rating-green-bg text-rating-green shrink-0">
            <span
              className="material-symbols-outlined text-label-md text-rating-green-accent"
              style={{ fontVariationSettings: "'FILL' 1" }}
              aria-hidden="true"
            >
              star
            </span>
            <span className="font-label text-label-md tabular-nums">
              {item.rating.toFixed(1)} · {item.votes.toLocaleString()} votes
            </span>
          </div>
        ) : (
          <div className="inline-flex items-center gap-xs px-sm py-xs rounded-sm bg-surface-subtle text-text-secondary shrink-0">
            <span className="font-label text-label-sm">Unrated</span>
          </div>
        )}
      </header>

      <div className="flex flex-wrap items-center gap-sm">
        {cuisineTags.map((tag) => (
          <span
            key={tag}
            className="px-sm py-xs rounded-sm bg-surface-subtle text-text-secondary font-label text-label-sm"
          >
            {tag}
          </span>
        ))}
        <span className="px-sm py-xs rounded-sm bg-surface-subtle text-text-primary font-label text-label-sm tabular-nums inline-flex items-center gap-xs">
          <span
            className="material-symbols-outlined text-label-sm text-text-secondary"
            aria-hidden="true"
          >
            payments
          </span>
          {item.estimated_cost}
        </span>
      </div>

      <div className="bg-canvas border border-border border-l-2 border-l-primary rounded p-md flex flex-col gap-xs">
        <span className="font-label text-label-sm text-primary inline-flex items-center gap-xs">
          <span className="material-symbols-outlined text-label-md" aria-hidden="true">
            auto_awesome
          </span>
          Why this fits
        </span>
        <p className="font-body text-body-sm text-text-secondary text-pretty">
          {item.explanation}
        </p>
      </div>
    </article>
  );
}
