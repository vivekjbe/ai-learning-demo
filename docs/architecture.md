# System Architecture — AI-Powered Restaurant Recommendation System

This document defines the detailed technical architecture for building the **AI-Powered Restaurant Recommendation System (Zomato Use Case)** specified in [problemStatement.md](file:///Users/vivekpriya/Vivek%20AI%20Learning/ai-learning-demo/docs/problemStatement.md).

---

## 1. Architectural Approach & Design Principles

The system uses a **Hybrid Retrieve-Filter-Rank Architecture** that pairs deterministic structured filtering over the Zomato dataset with LLM-based semantic reasoning and explanation generation:

1. **Deterministic Filtering First, LLM Reasoning Second:** The dataset (`ManikaSaini/zomato-restaurant-recommendation`) contains tens of thousands of rows. Passing raw tabular data directly to an LLM is slow, expensive, and prone to context overflow. Instead, structured SQL/dataframe filters narrow the dataset to a small, high-signal candidate pool (top 15–25 restaurants), and the LLM ranks and explains only those candidates.
2. **Strict Groundedness (Zero Hallucination):** The LLM must never invent restaurants, prices, or ratings. Candidates are passed with stable IDs and verified metadata, and the output parser validates that every recommended restaurant exists in the candidate set.
3. **Graceful Degradation:** If strict filters match zero restaurants, a progressive relaxation policy widens constraints and notifies the user. If the LLM API fails or times out, a deterministic score-based fallback returns ranked results with template explanations.
4. **Provider-Agnostic LLM Layer:** An abstract LLM gateway isolates prompt execution and structured output parsing from any single model vendor.

---

## 2. High-Level System Architecture

```mermaid
flowchart TB
    subgraph Client["Presentation & UI Layer"]
        UI["Web UI (Streamlit / React)"]
        API_Client["API Consumers"]
    end

    subgraph App["Application & API Layer (FastAPI)"]
        Validator["Input Validator & Normalizer"]
        Orchestrator["Recommendation Orchestrator"]
        Formatter["Output Formatter"]
    end

    subgraph Integration["Integration & Retrieval Layer"]
        FilterEngine["Structured Filter Engine"]
        Relaxation["Constraint Relaxation Policy"]
        Scorer["Pre-Ranker & Context Builder"]
    end

    subgraph AI["Recommendation Engine (LLM)"]
        PromptBuilder["Prompt Builder"]
        LLMClient["Provider-Agnostic LLM Client"]
        OutputGuard["Structured Output & Grounding Validator"]
    end

    subgraph Data["Data Ingestion & Storage"]
        HFLoader["Hugging Face Dataset Loader"]
        ETL["Cleaning, Deduplication & Feature Pipeline"]
        DB[("SQLite / DuckDB + Parquet Store")]
    end

    HFLoader --> ETL --> DB
    UI --> Validator
    API_Client --> Validator
    Validator --> Orchestrator
    Orchestrator --> FilterEngine
    DB --> FilterEngine
    FilterEngine --> Relaxation
    Relaxation --> Scorer
    Scorer --> PromptBuilder
    PromptBuilder --> LLMClient
    LLMClient --> OutputGuard
    OutputGuard --> Formatter
    Formatter --> UI
    Formatter --> API_Client
```

---

## 3. End-to-End Request Lifecycle

```mermaid
sequenceDiagram
    actor User
    participant UI as Web UI / API
    participant Val as Input Validator
    participant Filter as Filter & Pre-Ranker
    participant DB as Local Restaurant Store
    participant LLM as LLM Recommendation Engine

    User->>UI: Submit preferences (location, budget, cuisine, min_rating, extra)
    UI->>Val: Validate & normalize request schema
    Val->>Filter: Normalized Query Object
    Filter->>DB: Query structured filters (location, budget range, cuisine, rating)
    DB-->>Filter: Matching rows
    alt 0 matches found
        Filter->>DB: Relax secondary constraints (budget / min_rating) & flag relaxation
        DB-->>Filter: Relaxed candidate rows
    end
    Filter->>Filter: Deduplicate, compute heuristic score, select Top 20 candidates
    Filter->>LLM: Structured prompt (user preferences + Top 20 compact JSON candidates)
    LLM-->>Filter: Ranked IDs, tailored explanations, optional summary (JSON)
    Filter->>Filter: Verify all IDs exist in candidate set & hydrate full fields
    Filter-->>UI: Top K formatted recommendations + summary
    UI-->>User: Display Restaurant Name, Cuisine, Rating, Cost & AI Explanation
```

---

## 4. Detailed Component Design

### 4.1 Stage 1 — Data Ingestion & Preprocessing Pipeline

The pipeline ingests the Hugging Face dataset **`ManikaSaini/zomato-restaurant-recommendation`** (17 raw columns) once at build/startup time (or via a scheduled refresh job) and persists a clean, query-optimized local store.

#### Raw-to-Normalized Schema Mapping

| Raw Dataset Column | Issue in Raw Data | Preprocessing & Normalization | Normalized Field(s) |
| --- | --- | --- | --- |
| `name`, `address` | Same restaurant appears across multiple `listed_in(type)` entries | Normalize whitespace/casing; deduplicate on `(name_norm, address_norm)`, merging `listed_in(type)` tags and keeping highest `votes` | `restaurant_id` (deterministic hash), `name`, `address` |
| `location`, `listed_in(city)` | Neighborhood vs. city hub naming (primarily Bangalore localities) | Lowercase/trim index for partial & fuzzy matching across both `location` and `listed_in(city)` | `location`, `city_area` |
| `cuisines` | Comma-separated string (e.g., `"North Indian, Chinese"`) | Split into normalized list/array of lowercase tokens for exact & multi-cuisine filtering | `cuisines` (list), `cuisines_display` (str) |
| `rate` | Strings like `"4.1/5"`, `"NEW"`, `"-"`, or `null` | Regex-extract float numerator; map `"NEW"` / `"-"` / invalid to `NULL` | `rating` (`float \| null`) |
| `votes` | Integer vote count | Cast to `int`, default `0` | `votes` (`int`) |
| `approx_cost(for two people)` | Formatted strings with commas (e.g., `"1,200"`) or nulls | Strip commas, cast to `int`; derive budget tier | `cost_for_two` (`int \| null`), `budget_tier` (`low \| medium \| high`) |
| `rest_type`, `listed_in(type)` | Comma-separated tags (`"Casual Dining"`, `"Quick Bites"`, `"Delivery"`) | Tokenize into searchable tags for preference matching (e.g., *quick service*, *family-friendly*) | `rest_types` (list), `service_types` (list) |
| `online_order`, `book_table` | `"Yes"` / `"No"` strings | Convert to boolean flags | `has_online_order` (`bool`), `has_table_booking` (`bool`) |
| `dish_liked`, `reviews_list` | Unstructured text / serialized list of `(rating, review)` tuples | Parse top 2–3 representative review snippets (truncated to save tokens) and extract popular dishes | `popular_dishes` (list), `review_highlights` (list) |

#### Budget Tier Calibration (Configurable)
- **`low`**: `cost_for_two <= 500`
- **`medium`**: `500 < cost_for_two <= 1200`
- **`high`**: `cost_for_two > 1200`

*(Thresholds should live in configuration so they can be tuned against dataset percentiles.)*

#### Storage Choice
- **Primary Store:** **DuckDB** or **SQLite** backed by a cleaned **Parquet** file (`data/processed/restaurants.parquet`).
  - Zero external infrastructure required for local setup.
  - Sub-10ms SQL filtering on `location`, `budget_tier`, `rating`, and `cuisines`.
  - Easy migration path to PostgreSQL if deployed as a multi-user production service.

---

### 4.2 Stage 2 — User Input & Validation Layer

#### Request Schema (`UserPreferences`)
```json
{
  "location": "Koramangala",
  "budget": "medium",
  "cuisine": "Italian",
  "min_rating": 4.0,
  "additional_preferences": "family-friendly, quiet ambiance",
  "top_k": 5
}
```

#### Validation Rules
- **`location`** (`str`, optional or required depending on UI mode): Normalized (trimmed, case-insensitive). Matched against `location`, `city_area`, and `address`. If the dataset contains only specific cities/localities (e.g., Bangalore neighborhoods), the validator exposes an endpoint `/metadata/locations` to populate UI dropdowns/autocomplete and prevent mismatched city queries.
- **`budget`** (`enum: "low" | "medium" | "high" | null`): Mapped to numeric `cost_for_two` bounds.
- **`cuisine`** (`str | list[str]`, optional): Supports single or multiple cuisines; matched case-insensitively against normalized `cuisines`.
- **`min_rating`** (`float`, `0.0`–`5.0`, default `0.0`): Filters `rating >= min_rating`.
- **`additional_preferences`** (`str`, optional): Free-text string (e.g., `"family-friendly"`, `"quick service"`, `"table booking"`, `"rooftop"`). Used in both soft-feature scoring and LLM reasoning.
- **`top_k`** (`int`, default `5`, range `1`–`10`): Number of final recommendations to return.

---

### 4.3 Stage 3 — Integration & Candidate Filtering Layer

This layer bridges structured database records and the LLM prompt window.

#### Step 1: Hard Filtering
Execute a parameterized SQL query against the cleaned dataset:
- `location` matches `location`, `city_area`, or `address` (`ILIKE` / normalized substring).
- `budget_tier` matches requested tier (or numeric `cost_for_two` range).
- `cuisine` intersects `cuisines`.
- `rating >= min_rating` (excluding `NULL` ratings when `min_rating > 0`).

#### Step 2: Progressive Relaxation Policy (Zero-Result Handling)
If the strict query returns fewer than `top_k` candidates, relax constraints in controlled order while recording which constraints were relaxed (to inform the LLM and user):
1. Relax `budget_tier` by ±1 adjacent band (e.g., `medium` includes upper `low` / lower `high`).
2. Lower `min_rating` by `0.3` (down to `3.0`).
3. Broaden `location` from specific neighborhood to `city_area` / nearby hubs.

#### Step 3: Heuristic Pre-Ranking & Candidate Cap
Before invoking the LLM, rank filtered matches down to **N = 20 candidates** using a composite deterministic score:
- **Bayesian Weighted Rating:** Balances high `rating` with `votes` count so a 4.9 with 2 votes doesn't outrank a 4.6 with 1,500 votes:
  $$\text{WeightedRating} = \frac{v}{v + m} \cdot R + \frac{m}{v + m} \cdot C$$
  where $R$ is restaurant rating, $v$ is `votes`, $C$ is dataset mean rating, and $m$ is minimum vote threshold (e.g., 50).
- **Preference Keyword / Attribute Boost:** Maps common keywords in `additional_preferences` to structured columns:
  - *"quick service" / "fast" / "delivery"* → boost `Quick Bites`, `Delivery`, `has_online_order = true`
  - *"family-friendly" / "dinner" / "reservation"* → boost `Casual Dining`, `Fine Dining`, `has_table_booking = true`
  - General keywords → lightweight text match against `popular_dishes`, `rest_types`, and `review_highlights`.

#### Step 4: Compact Context Serialization
Each of the top 20 candidates is serialized into a minimal token-efficient JSON object (omitting URLs, phone numbers, and raw full review dumps):
```json
{
  "id": "r_1042",
  "name": "Truffles",
  "location": "Koramangala 5th Block",
  "cuisines": ["American", "Burger", "Cafe"],
  "rating": 4.7,
  "votes": 14820,
  "cost_for_two": 900,
  "rest_types": ["Cafe", "Casual Dining"],
  "table_booking": false,
  "online_order": true,
  "popular_dishes": ["All American Cheese Burger", "Ferrero Rocher Shake"],
  "review_highlights": ["Great burgers and quick service even on weekends."]
}
```

---

### 4.4 Stage 4 — Recommendation Engine (LLM Layer)

#### Prompt Design
- **System Prompt:**
  - Role: Expert local dining concierge.
  - Strict grounding rule: *"You must ONLY select and rank restaurants from the provided `candidates` list using their exact `id`. Do not invent restaurants, modify ratings, or fabricate costs."*
  - Ranking criteria: Balance user's primary criteria (`location`, `budget`, `cuisine`, `min_rating`) with nuanced fit for `additional_preferences` using `rest_types`, `popular_dishes`, `table_booking`/`online_order`, and `review_highlights`.
  - Explanation style: Concise (2–3 sentences), specific to the restaurant's actual attributes and why it matches the user's request.
- **User Prompt:**
  - Structured user preferences + relaxation notice (if any constraints were relaxed).
  - Compact JSON array of candidate restaurants.
  - Requested `top_k` count.

#### Structured Output Schema
Enforce JSON schema / Pydantic structured output from the LLM:
```json
{
  "summary": "Brief 1-2 sentence overview of the best matching options.",
  "recommendations": [
    {
      "restaurant_id": "r_1042",
      "rank": 1,
      "explanation": "Matches your medium budget and Koramangala location with a 4.7 rating across 14k+ votes..."
    }
  ]
}
```

#### Post-LLM Grounding & Hydration Guard
1. Parse LLM JSON against the Pydantic output schema.
2. Verify every `restaurant_id` exists in the sent `candidates` map; discard any invalid/hallucinated IDs.
3. Hydrate canonical fields (`name`, `cuisines`, `rating`, `cost_for_two`, `location`) directly from the **database candidate record** (never trust LLM-echoed numbers).
4. **Fallback Path:** If the LLM call fails, times out, or produces invalid output after 1 retry, fall back to the top `top_k` deterministic pre-ranked candidates with template-generated explanations.

---

### 4.5 Stage 5 — Output Display & API Layer

#### REST API Endpoints (FastAPI)
- `GET /health` — Service health & dataset readiness check.
- `GET /metadata/filters` — Available locations, cuisines, and budget tiers from the loaded dataset (used to populate UI controls).
- `POST /recommendations` — Accepts `UserPreferences`, runs the pipeline, and returns:
  - `summary` (optional AI-generated overview)
  - `relaxed_constraints` (list of any relaxed filters, empty if exact match)
  - `recommendations` (ordered list of items):
    - `rank`
    - `restaurant_name`
    - `location`
    - `cuisine`
    - `rating`
    - `estimated_cost` (cost for two + budget tier)
    - `explanation` (AI-generated explanation)

#### Frontend Display
A clean interactive web UI (e.g., **Streamlit** for rapid Python-native prototyping, or **React/Next.js** consuming FastAPI) displaying:
- Sidebar / form inputs for Location, Budget (`low`/`medium`/`high`), Cuisine, Minimum Rating slider, and Additional Preferences text box.
- An optional AI summary banner at the top of results.
- Ranked recommendation cards showing **Restaurant Name**, **Cuisine**, **Rating** (with vote count), **Estimated Cost**, and the **AI-generated explanation**.

---

## 5. Proposed Project Directory Structure

```text
ai-learning-demo/
├── docs/
│   ├── problemStatement.txt
│   ├── problemStatement.md
│   └── architecture.md
├── data/
│   ├── raw/                        # Cached Hugging Face download (gitignored)
│   └── processed/                  # Cleaned Parquet / SQLite / DuckDB store (gitignored)
├── src/
│   ├── config/
│   │   └── settings.py             # Env vars, budget thresholds, LLM config
│   ├── ingestion/
│   │   ├── loader.py               # Load ManikaSaini/zomato-restaurant-recommendation
│   │   ├── cleaner.py              # Normalize ratings, cost, cuisines, deduplicate
│   │   └── store.py                # Build & query DuckDB/SQLite store
│   ├── models/
│   │   └── schemas.py              # Pydantic models: UserPreferences, Candidate, RecommendationResponse
│   ├── retrieval/
│   │   ├── filter_engine.py        # SQL filtering & progressive constraint relaxation
│   │   └── pre_ranker.py           # Bayesian rating & preference keyword scoring
│   ├── llm/
│   │   ├── client.py               # Provider-agnostic LLM interface + retries/timeout
│   │   ├── prompt_builder.py       # System/user prompt templates & context serialization
│   │   └── engine.py               # Structured output parsing, grounding check & fallback
│   ├── api/
│   │   └── app.py                  # FastAPI application & routes
│   └── ui/
│       └── streamlit_app.py        # Interactive user interface
├── scripts/
│   └── build_dataset.py            # CLI script to run Stage 1 ingestion pipeline
├── tests/
│   ├── test_cleaner.py             # Unit tests for rating/cost parsing & deduplication
│   ├── test_filter_engine.py       # Filter & constraint relaxation tests
│   ├── test_llm_engine.py          # Mocked LLM grounding & fallback tests
│   └── test_api.py                 # End-to-end FastAPI endpoint tests
├── pyproject.toml                  # Dependencies & project metadata
└── .env.example                    # LLM_PROVIDER, LLM_MODEL, API keys
```

---

## 6. Cross-Cutting Concerns

- **Latency & Caching:**
  - Pre-processing runs offline via `scripts/build_dataset.py` so request time avoids CSV parsing.
  - Cache identical normalized `(UserPreferences)` responses in memory (TTL cache) to avoid redundant LLM calls.
- **Token Cost Control:**
  - Capping candidates at 15–20 items and truncating `review_highlights` keeps prompt size bounded (~1.5k–3k input tokens per request).
- **Observability & Evaluation:**
  - Log filter match counts, relaxation triggers, LLM latency, token usage, and fallback rate.
  - Evaluate recommendation quality with an offline test suite of golden queries (e.g., *"Koramangala, medium budget, Italian, >=4.0, family-friendly"*) verifying zero hallucinated IDs, constraint adherence, and explanation relevance.
- **Security & Configuration:**
  - Store LLM API keys strictly in environment variables (`.env`, never committed).
  - Sanitize `additional_preferences` input and enforce strict prompt boundaries + output ID verification to prevent prompt injection from altering output data.
