# Phase-Wise Implementation Plan — AI-Powered Restaurant Recommendation System

This implementation plan breaks down the build of the **AI-Powered Restaurant Recommendation System (Zomato Use Case)** into 7 sequential, verifiable phases derived from [problemStatement.md](file:///Users/vivekpriya/Vivek%20AI%20Learning/ai-learning-demo/docs/problemStatement.md) and [architecture.md](file:///Users/vivekpriya/Vivek%20AI%20Learning/ai-learning-demo/docs/architecture.md).

---

## Implementation Roadmap

```mermaid
flowchart LR
    P1["Phase 1: Setup & Schemas"] --> P2["Phase 2: Data Ingestion & ETL"]
    P2 --> P3["Phase 3: Filtering & Pre-Ranking"]
    P3 --> P4["Phase 4: LLM Engine & Grounding"]
    P4 --> P5["Phase 5: FastAPI Backend"]
    P5 --> P6["Phase 6: Interactive UI"]
    P6 --> P7["Phase 7: Evaluation & Hardening"]
```

| Phase | Focus Area | Primary Deliverables | Gate / Verification |
| --- | --- | --- | --- |
| **Phase 1** | Project Setup, Config & Schemas | `pyproject.toml`, `.env.example`, `settings.py`, `schemas.py` | Package installs cleanly; schema & config unit checks pass |
| **Phase 2** | Data Ingestion & Preprocessing | `loader.py`, `cleaner.py`, `store.py`, `build_dataset.py` | `test_cleaner.py` passes; local DuckDB/SQLite + Parquet built |
| **Phase 3** | Filtering & Pre-Ranking Layer | `filter_engine.py`, `pre_ranker.py` | `test_filter_engine.py` passes (filters, relaxation, top-20 cap) |
| **Phase 4** | LLM Recommendation Engine | `client.py`, `prompt_builder.py`, `engine.py` | `test_llm_engine.py` passes (grounding guard & fallback) |
| **Phase 5** | REST API Backend | `src/api/app.py`, caching & error handling | `test_api.py` passes via FastAPI `TestClient` |
| **Phase 6** | Interactive Presentation UI | `src/ui/streamlit_app.py` | End-to-end UI flow verified for sample preference queries |
| **Phase 7** | Evaluation, Logging & Docs | Golden-query evals, metrics logging, `README.md` | Full `pytest` suite green; live E2E smoke test passes |

---

## Phase 1: Project Setup, Configuration & Core Schemas

**Goal:** Establish the repository foundation, dependency management, environment configuration, and shared Pydantic contracts used across all downstream layers.

### Tasks
1. **Repository & Dependency Setup**
   - Create `pyproject.toml` with core dependencies (`datasets`, `pandas`/`polars`, `duckdb`, `pydantic`, `pydantic-settings`, `fastapi`, `uvicorn`, `streamlit`, `httpx`/`openai`, `pytest`).
   - Add `.gitignore` (ignoring `data/raw/`, `data/processed/`, `.env`, `__pycache__/`, `.venv/`).
   - Add `.env.example` documenting `LLM_PROVIDER=groq`, `LLM_MODEL=openai/gpt-oss-120b`, `GROQ_API_KEY`/`LLM_API_KEY`, `DATA_PATH`, and `DB_PATH`.
2. **Configuration Management (`src/config/settings.py`)**
   - Implement `Settings` using `pydantic-settings`.
   - Define configurable budget tier boundaries (`low <= 500`, `500 < medium <= 1200`, `high > 1200`), candidate cap (`MAX_CANDIDATES = 20`), Bayesian rating smoothing constant (`m = 50`), Groq provider defaults (`groq`, `openai/gpt-oss-120b`), and LLM timeout/retry parameters.
3. **Domain & API Schemas (`src/models/schemas.py`)**
   - `UserPreferences`: `location`, `budget` (`low | medium | high | None`), `cuisine`, `min_rating` (`0.0–5.0`), `additional_preferences`, `top_k` (`1–10`).
   - `RestaurantCandidate`: internal normalized restaurant representation (`restaurant_id`, `name`, `location`, `city_area`, `cuisines`, `rating`, `votes`, `cost_for_two`, `budget_tier`, `rest_types`, `has_online_order`, `has_table_booking`, `popular_dishes`, `review_highlights`).
   - `RecommendationItem` & `RecommendationResponse`: final output contract matching [problemStatement.md](file:///Users/vivekpriya/Vivek%20AI%20Learning/ai-learning-demo/docs/problemStatement.md) (`restaurant_name`, `cuisine`, `rating`, `estimated_cost`, `explanation`, plus `summary` and `relaxed_constraints`).

### Exit Criteria
- Virtual environment installs without conflicts.
- `UserPreferences` validation rejects invalid ratings (`< 0` or `> 5`) and invalid budget tiers.

---

## Phase 2: Data Ingestion & Preprocessing Pipeline (Stage 1)

**Goal:** Load the Hugging Face dataset (`ManikaSaini/zomato-restaurant-recommendation`), clean and deduplicate all 17 raw columns, and persist an indexed local query store.

### Tasks
1. **Dataset Loader (`src/ingestion/loader.py`)**
   - Download/load `ManikaSaini/zomato-restaurant-recommendation` using Hugging Face `datasets` with local raw caching in `data/raw/`.
2. **Cleaning & Normalization (`src/ingestion/cleaner.py`)**
   - Parse `rate` strings (e.g., `"4.1/5"` → `4.1`, `"NEW"` / `"-"` / empty → `None`).
   - Parse `approx_cost(for two people)` by stripping commas (`"1,200"` → `1200`) and computing `budget_tier`.
   - Tokenize comma-separated `cuisines`, `rest_type`, and `listed_in(type)` into normalized lowercase lists while keeping display strings.
   - Convert `online_order` and `book_table` (`"Yes"`/`"No"`) to booleans.
   - Extract concise `popular_dishes` (from `dish_liked`) and truncated `review_highlights` (top 2–3 snippets from `reviews_list`).
   - Deduplicate records on normalized `(name, address)`, merging `listed_in(type)` tags and keeping the highest `votes` / freshest rating, generating a deterministic `restaurant_id`.
3. **Storage Layer (`src/ingestion/store.py`)**
   - Write cleaned dataset to `data/processed/restaurants.parquet` and materialize an indexed DuckDB/SQLite database.
   - Implement helper queries for metadata inspection (distinct locations, distinct cuisines, dataset mean rating `C`).
4. **CLI Build Script (`scripts/build_dataset.py`)**
   - Runnable entrypoint to execute `loader -> cleaner -> store` and print ingestion summary stats (raw rows, deduplicated rows, null counts).
5. **Unit Tests (`tests/test_cleaner.py`)**
   - Test parsing of malformed ratings, comma-separated costs, multi-cuisine splitting, and deduplication behavior.

### Exit Criteria
- `pytest tests/test_cleaner.py` passes 100%.
- Running `python scripts/build_dataset.py` creates `data/processed/` artifacts with zero unhandled exceptions.

---

## Phase 3: Integration, Filtering & Pre-Ranking Layer (Stages 2 & 3)

**Goal:** Filter the preprocessed restaurant store by user preferences, handle zero-match queries gracefully, and narrow candidates to a compact top-20 payload for the LLM.

### Tasks
1. **Structured Filter Engine (`src/retrieval/filter_engine.py`)**
   - Implement parameterized queries filtering by `location` (matching `location`, `city_area`, `address`), `budget_tier`, `cuisine` intersection, and `rating >= min_rating`.
   - Implement the **Progressive Constraint Relaxation Policy** when strict filtering yields `< top_k` candidates:
     1. Widen `budget_tier` to adjacent tier.
     2. Lower `min_rating` by `0.3` (floor `3.0`).
     3. Broaden `location` match to `city_area`.
   - Return both matched candidates and a `relaxed_constraints` list documenting any applied relaxations.
2. **Pre-Ranker & Context Serializer (`src/retrieval/pre_ranker.py`)**
   - Implement Bayesian weighted rating:
     $$\text{WeightedRating} = \frac{v}{v + m} \cdot R + \frac{m}{v + m} \cdot C$$
   - Add heuristic preference matching for `additional_preferences` (e.g., boosting `Quick Bites`/`has_online_order` for *"quick service"*, `Casual Dining`/`has_table_booking` for *"family-friendly"*, and keyword matches in `popular_dishes`/`review_highlights`).
   - Cap output to top `N = 20` candidates and serialize each into a compact token-efficient JSON dictionary.
3. **Unit Tests (`tests/test_filter_engine.py`)**
   - Test exact multi-filter queries, relaxation trigger order, Bayesian tie-breaking (high votes vs. low votes), and compact payload size.

### Exit Criteria
- `pytest tests/test_filter_engine.py` passes.
- Typical filter queries execute in `< 50ms` against the local store and always return `<= 20` compact candidate payloads.

---

## Phase 4: LLM Recommendation & Grounding Engine (Stage 4)

**Goal:** Build the LLM prompt pipeline that ranks candidates, generates personalized explanations and an optional summary, and enforces strict zero-hallucination guarantees.

### Tasks
1. **Provider-Agnostic LLM Client with Groq Adapter (`src/llm/client.py`)**
   - Define an abstract `BaseLLMClient` interface with `GroqLLMClient` as the default concrete adapter (using Groq's OpenAI-compatible endpoint `https://api.groq.com/openai/v1` and `openai/gpt-oss-120b`, plus `OpenAICompatibleLLMClient` for other vendors), with configurable timeout, retry on transient errors, and structured JSON mode (`response_format={"type": "json_object"}`).
   - Support both `GROQ_API_KEY` and `LLM_API_KEY` in `build_llm_client(settings)`.
2. **Prompt Builder (`src/llm/prompt_builder.py`)**
   - Craft the system prompt enforcing strict candidate-only selection by `restaurant_id`, no fabrication of prices/ratings, and concise 2–3 sentence explanations tailored to `additional_preferences`.
   - Format the user prompt with `UserPreferences`, any `relaxed_constraints` notice, `top_k`, and the compact JSON candidate list.
3. **Recommendation Engine & Grounding Validator (`src/llm/engine.py`)**
   - Invoke `LLMClient`, parse JSON into an internal LLM output schema, and validate every returned `restaurant_id` against the candidate dictionary.
   - Hydrate canonical display fields (`name`, `cuisines`, `rating`, `cost_for_two`) directly from the candidate record rather than trusting LLM text.
   - Implement deterministic fallback: if the LLM call fails, times out, or returns zero valid IDs, return top `top_k` pre-ranked candidates with deterministic template explanations.
4. **Unit Tests (`tests/test_llm_engine.py`)**
   - Mock LLM client to test: happy-path ranking & hydration, filtering out hallucinated `restaurant_id`s, malformed JSON handling, and timeout fallback behavior.

### Exit Criteria
- `pytest tests/test_llm_engine.py` passes without making live network calls.
- Live manual smoke test with a configured API key returns grounded, well-reasoned recommendations.

---

## Phase 5: REST API Layer (Stage 5 Backend)

**Goal:** Expose the recommendation pipeline and dataset metadata through clean, documented HTTP endpoints.

### Tasks
1. **FastAPI Application (`src/api/app.py`)**
   - `GET /health`: confirms DB availability and row count.
   - `GET /metadata/filters`: returns sorted locations, cuisines, and budget tier definitions from the store.
   - `POST /recommendations`: validates `UserPreferences`, checks an in-memory TTL cache, runs `FilterEngine -> PreRanker -> LLMEngine`, and returns `RecommendationResponse`.
   - Add global exception handlers and structured request/response logging.
2. **API Integration Tests (`tests/test_api.py`)**
   - Use FastAPI `TestClient` with a fixture database and mocked LLM client to test `/health`, `/metadata/filters`, `/recommendations` (valid, relaxed, validation-error 422, and cache-hit paths).

### Exit Criteria
- `pytest tests/test_api.py` passes.
- Swagger UI (`/docs`) renders complete request/response schemas.

---

## Phase 6: Interactive User Interface (Stage 5 Frontend)

**Goal:** Build a user-friendly frontend where users enter dining preferences and view ranked recommendations with AI explanations.

### Tasks
1. **Streamlit Application (`src/ui/streamlit_app.py`)**
   - Load filter options (`locations`, `cuisines`) from `/metadata/filters` (or directly via service layer).
   - Provide preference controls: Location selector/autocomplete, Budget radio (`low`, `medium`, `high`), Cuisine multiselect/dropdown, Minimum Rating slider (`0.0–5.0`), Additional Preferences text input, and Top-K selector.
   - Render results cleanly:
     - Optional AI summary banner at the top.
     - Warning/info banner if constraints were relaxed.
     - Card/list layout showing **Restaurant Name**, **Cuisine**, **Rating** (with vote count), **Estimated Cost**, and **AI-Generated Explanation** for each recommendation.
   - Handle loading spinners, empty states, and API error messages gracefully.

### Exit Criteria
- Launching the UI displays populated location/cuisine controls and renders formatted recommendation cards for end-to-end queries.

---

## Phase 7: End-to-End Evaluation, Observability & Hardening

**Goal:** Validate recommendation quality across realistic user scenarios, add operational visibility, and finalize project documentation.

### Tasks
1. **Observability & Metrics Logging**
   - Log per-request telemetry: filter match count, whether relaxation triggered, LLM latency (ms), prompt/completion token usage, and fallback activation.
2. **Golden-Query Evaluation Suite**
   - Create a small curated set of benchmark queries (e.g., *"Koramangala, medium, Italian, >=4.0, family-friendly"*, *"Indiranagar, low, South Indian, quick service"*, *"High budget fine dining, >=4.5"*).
   - Verify 100% ID groundedness, constraint satisfaction, and acceptable end-to-end latency.
3. **Final Documentation (`README.md`)**
   - Document prerequisites, `.env` setup, dataset build command (`scripts/build_dataset.py`), API & UI startup commands, and test execution (`pytest`).

### Exit Criteria
- Full `pytest` suite passes with zero failures.
- Golden-query evaluation confirms zero hallucinated restaurants and consistent formatting across all required output fields.
