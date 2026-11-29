export type BudgetTier = "low" | "medium" | "high";

export interface UserPreferencesPayload {
  location: string | null;
  budget: BudgetTier | null;
  cuisine: string[] | null;
  min_rating: number;
  additional_preferences: string | null;
  top_k: number;
}

export interface RecommendationItem {
  rank: number;
  restaurant_id: string;
  restaurant_name: string;
  location: string;
  cuisine: string;
  rating: number | null;
  votes: number;
  estimated_cost: string;
  cost_for_two: number | null;
  budget_tier: BudgetTier | null;
  explanation: string;
}

export interface RecommendationResponse {
  summary: string | null;
  relaxed_constraints: string[];
  used_fallback: boolean;
  total_candidates_matched: number;
  message: string | null;
  recommendations: RecommendationItem[];
}

export interface FilterMetadata {
  locations: string[];
  cuisines: string[];
  budget_tiers: BudgetTier[];
  total_restaurants: number;
}

export interface HealthResponse {
  status: "ok" | "degraded";
  dataset_ready: boolean;
  total_restaurants: number;
}

export interface FilterFormState {
  selectedLocation: string;
  customLocation: string;
  budget: BudgetTier | null;
  cuisines: string[];
  minRating: number;
  additionalPreferences: string;
  topK: number;
}
