# Deployment Plan — Railway (Backend) & Vercel (Latest Frontend)

This document details the end-to-end deployment plan for publishing the **AI-Powered Restaurant Recommendation System** (`ai-learning-demo`) using **Railway** for the FastAPI + DuckDB backend and **Vercel** for the latest Vite + React + Tailwind frontend (`frontend/`).

---

## 1. Production Architecture

```mermaid
flowchart LR
    User["User Browser"] --> Vercel["Vercel Edge CDN<br/>(frontend/ React + Vite SPA)"]
    Vercel -- "HTTPS JSON API<br/>(VITE_API_BASE_URL)" --> Railway["Railway Web Service<br/>(FastAPI + Uvicorn + DuckDB)"]
    Railway -- "OpenAI-Compatible JSON Mode" --> Groq["Groq API<br/>(openai/gpt-oss-120b)"]
    HF["Hugging Face Hub<br/>(ManikaSaini/zomato-restaurant-recommendation)"] -. "Build / Init ETL<br/>(scripts/build_dataset.py)" .-> Railway
```

| Layer | Platform | Source Directory | Public Entrypoint / Artifact |
| --- | --- | --- | --- |
| **Frontend (Latest UI)** | Vercel | `frontend/` | Static SPA bundle (`frontend/dist`) |
| **Backend API & Store** | Railway | Repo root (`src/`, `scripts/`, `pyproject.toml`) | `uvicorn src.api.app:app --host 0.0.0.0 --port ${PORT:-8000}` |
| **LLM Inference** | Groq Cloud | Configured via env vars | `https://api.groq.com/openai/v1` |

---

## 2. Pre-Deployment Preparation (Code & Config Changes)

Before creating the Railway and Vercel projects, apply these small production-readiness updates in the repository:

### 2.1 Configurable CORS Origins on FastAPI
Currently [src/api/app.py](file:///Users/vivekpriya/Vivek%20AI%20Learning/ai-learning-demo/src/api/app.py#L98-L109) hardcodes local origins (`localhost:5173`, `127.0.0.1:5173`, `localhost:4173`, `127.0.0.1:4173`).

- **Change needed:**
  1. Add `cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"` and `cors_origin_regex: str | None = None` to `Settings` in [src/config/settings.py](file:///Users/vivekpriya/Vivek%20AI%20Learning/ai-learning-demo/src/config/settings.py).
  2. Update `CORSMiddleware` in [src/api/app.py](file:///Users/vivekpriya/Vivek%20AI%20Learning/ai-learning-demo/src/api/app.py) to parse `cfg.cors_origins` (comma-separated) and optionally pass `allow_origin_regex=cfg.cors_origin_regex` (e.g., `https://.*\.vercel\.app` for Vercel preview deployments).

### 2.2 Dataset Availability on Railway (`data/processed/restaurants.duckdb`)
Because `data/raw/` and `data/processed/` are excluded by [.gitignore](file:///Users/vivekpriya/Vivek%20AI%20Learning/ai-learning-demo/.gitignore), a fresh Railway container will not have `restaurants.duckdb` unless it is built during deployment.

- **Recommended Strategy — Bake Cleaned Store During Docker Build:**
  Create a root `Dockerfile` for Railway that:
  1. Uses `python:3.12-slim`
  2. Installs project dependencies (`pip install --no-cache-dir .`)
  3. Runs `python scripts/build_dataset.py` during image build to create `data/processed/restaurants.duckdb` and `data/processed/restaurants.parquet`
  4. Removes `data/raw/` (`rm -rf data/raw`) after the build succeeds to keep the final container image slim while preserving fast sub-second startup
  5. Starts Uvicorn on Railway's dynamic `$PORT`:
     ```dockerfile
     CMD ["sh", "-c", "uvicorn src.api.app:app --host 0.0.0.0 --port ${PORT:-8000}"]
     ```
- **Alternative Strategy — Persistent Railway Volume:**
  Mount a Railway Volume at `/app/data` and run an idempotent startup command that builds the dataset only if `data/processed/restaurants.duckdb` does not exist yet.

### 2.3 Railway Deployment Config (`railway.toml`)
Add a `railway.toml` at the repository root:
```toml
[build]
builder = "DOCKERFILE"
dockerfilePath = "Dockerfile"

[deploy]
healthcheckPath = "/health"
healthcheckTimeout = 60
restartPolicyType = "ON_FAILURE"
restartPolicyMaxRetries = 3
```

### 2.4 Vercel SPA Routing Config (`frontend/vercel.json`)
Add `frontend/vercel.json` to ensure clean client-side routing and caching headers if needed:
```json
{
  "rewrites": [
    { "source": "/(.*)", "destination": "/index.html" }
  ]
}
```

---

## 3. Backend Deployment Plan — Railway

### Step 1: Create Railway Project & Service
1. Sign in to [Railway](https://railway.app) and click **New Project → Deploy from GitHub repo**.
2. Select `vivekjbe/ai-learning-demo` (`main` branch).
3. Ensure Railway detects the root `Dockerfile` / `railway.toml`.

### Step 2: Configure Railway Environment Variables
In the Railway service **Variables** tab, configure:

| Variable | Value | Notes |
| --- | --- | --- |
| `APP_ENV` | `production` | Sets environment mode |
| `LOG_LEVEL` | `INFO` | Structured logs with `SecretRedactingFilter` active |
| `LLM_PROVIDER` | `groq` | Default provider (`GroqLLMClient`) |
| `LLM_MODEL` | `openai/gpt-oss-120b` | Active Groq model supporting `json_mode` |
| `GROQ_API_KEY` | `<your_groq_api_key>` | Store as secret variable |
| `LLM_TIMEOUT_SECONDS` | `15.0` | Timeout per Groq call before retry/fallback |
| `LLM_MAX_RETRIES` | `1` | Transient retry count |
| `CACHE_TTL_SECONDS` | `300` | In-memory TTL cache for non-fallback responses |
| `CORS_ORIGINS` | `https://<your-app>.vercel.app` | Update right after Step 4 (Vercel URL assigned) |
| `CORS_ORIGIN_REGEX` | `https://.*\.vercel\.app` | Optional: allows Vercel preview deployments |
| `HF_TOKEN` | `<optional_hf_token>` | Optional during Docker build for higher HF download limits |

*(Do **not** hardcode `PORT`; Railway injects `PORT` automatically at runtime.)*

### Step 3: Expose Public Domain & Verify Healthcheck
1. Go to **Settings → Networking → Generate Domain** to obtain your HTTPS backend URL (e.g., `https://ai-learning-demo-production.up.railway.app`).
2. Wait for the build and `/health` healthcheck to pass.
3. Verify:
   ```bash
   curl https://<your-railway-domain>/health
   # Expected: {"status":"ok","dataset_ready":true,"total_restaurants":12493}
   ```

---

## 4. Latest Frontend Deployment Plan — Vercel

### Step 1: Import Repository in Vercel
1. Sign in to [Vercel](https://vercel.com) and click **Add New… → Project**.
2. Import `vivekjbe/ai-learning-demo`.

### Step 2: Configure Build & Root Directory
Set the following in Vercel's **Configure Project** screen:

| Setting | Value |
| --- | --- |
| **Root Directory** | `frontend` |
| **Framework Preset** | `Vite` |
| **Install Command** | `npm install` |
| **Build Command** | `npm run build` *(runs `tsc -b && vite build`)* |
| **Output Directory** | `dist` |

### Step 3: Set Frontend Environment Variable
In **Environment Variables** (Production & Preview):

| Variable | Value |
| --- | --- |
| `VITE_API_BASE_URL` | `https://<your-railway-domain>` *(no trailing slash)* |

*(Note: [frontend/src/api/client.ts](file:///Users/vivekpriya/Vivek%20AI%20Learning/ai-learning-demo/frontend/src/api/client.ts#L8) reads `import.meta.env.VITE_API_BASE_URL` at build time, so trigger a redeploy in Vercel if you ever change this URL.)*

### Step 4: Deploy & Link CORS Back to Railway
1. Click **Deploy** and note the assigned Vercel production URL (e.g., `https://ai-learning-demo.vercel.app`).
2. Confirm `CORS_ORIGINS` in Railway includes that exact `https://ai-learning-demo.vercel.app` URL (and trigger a quick Railway redeploy if updated).

---

## 5. Post-Deployment Verification Checklist

Run these checks immediately after both deployments go green:

| Check | How to Verify | Expected Result |
| --- | --- | --- |
| **1. Backend Health** | `GET https://<railway-url>/health` | `200 OK`, `dataset_ready: true`, `total_restaurants: 12493` |
| **2. Filter Metadata** | `GET https://<railway-url>/metadata/filters` | `200 OK` with populated `locations` and `cuisines` |
| **3. Frontend Landing** | Open `https://<vercel-url>` | Header badge shows green `12,493 Restaurants Indexed`; sidebar dropdowns populated; zero browser console/CORS errors |
| **4. Live Groq Query** | Click preset *"Italian in Koramangala · Medium Budget · Family-friendly"* | Loading skeletons appear → `AISummaryCard` + ranked `RestaurantCard`s render (`used_fallback: false` in Network tab) |
| **5. Relaxation & Empty States** | Query `Jayanagar + High + Japanese + 4.7+` and `Delhi` | Relaxation warning banner renders for sparse query; `"No matching restaurants found"` + `"Reset Filters"` renders for `Delhi` |
| **6. Mobile Responsiveness** | Resize browser `< 1024px` | Sidebar collapses cleanly behind top-right `Filters` toggle button |

---

## 6. Operations, Rate Limits & Rollback

- **Groq Rate-Limit Resilience:** If free-tier Groq TPM limits (`429 Too Many Requests`) are hit under burst traffic, `RecommendationEngine` automatically activates deterministic Bayesian fallback (`used_fallback: true`) and avoids poisoning the `TTLCache`, so subsequent requests recover automatically.
- **Secret Hygiene:** `SecretRedactingFilter` in [src/config/logging.py](file:///Users/vivekpriya/Vivek%20AI%20Learning/ai-learning-demo/src/config/logging.py) scrubs `GROQ_API_KEY` and `Bearer` tokens from Railway logs.
- **Zero-Downtime Rollback:**
  - **Vercel:** Promote any previous deployment instantly from **Deployments → Instant Rollback**.
  - **Railway:** Redeploy any previous healthy build snapshot from the **Deployments** tab.
- **Dataset Refresh:** Trigger a manual redeploy on Railway (or run `python scripts/build_dataset.py` if using a persistent Volume) whenever refreshing the Hugging Face dataset.
