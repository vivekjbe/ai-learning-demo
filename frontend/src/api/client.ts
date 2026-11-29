import type {
  FilterMetadata,
  HealthResponse,
  RecommendationResponse,
  UserPreferencesPayload,
} from "../types/api";

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");

export class ApiError extends Error {
  readonly statusCode?: number;

  constructor(message: string, statusCode?: number) {
    super(message);
    this.name = "ApiError";
    this.statusCode = statusCode;
  }
}

async function parseErrorDetail(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: unknown };
    if (typeof body.detail === "string" && body.detail.trim()) {
      return body.detail;
    }
    if (Array.isArray(body.detail)) {
      return body.detail
        .map((err) => (typeof err === "object" && err && "msg" in err ? String(err.msg) : String(err)))
        .join("; ");
    }
  } catch {
    // Ignore non-JSON error bodies
  }
  return response.statusText || `HTTP ${response.status}`;
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, {
      ...init,
      headers: {
        "Content-Type": "application/json",
        ...(init?.headers ?? {}),
      },
    });
  } catch {
    throw new ApiError(
      "Cannot connect to the API backend. Ensure FastAPI is running on port 8000."
    );
  }

  if (!response.ok) {
    const detail = await parseErrorDetail(response);
    throw new ApiError(detail, response.status);
  }

  return (await response.json()) as T;
}

export function fetchHealth(): Promise<HealthResponse> {
  return requestJson<HealthResponse>("/health");
}

export function fetchFilterMetadata(): Promise<FilterMetadata> {
  return requestJson<FilterMetadata>("/metadata/filters");
}

export function fetchRecommendations(
  payload: UserPreferencesPayload
): Promise<RecommendationResponse> {
  return requestJson<RecommendationResponse>("/recommendations", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}
