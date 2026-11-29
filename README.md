# AI-Powered Restaurant Recommendation System (Zomato Use Case)

An AI-powered restaurant recommendation service inspired by Zomato that combines structured DuckDB filtering over the Hugging Face dataset [`ManikaSaini/zomato-restaurant-recommendation`](https://huggingface.co/datasets/ManikaSaini/zomato-restaurant-recommendation) with Groq LLM ranking and personalized explanations.

## Documentation

- [Problem Statement](docs/problemStatement.md)
- [System Architecture](docs/architecture.md)
- [Phase-Wise Implementation Plan](docs/implementationPlan.md)
- [Edge Cases & Corner Scenarios](docs/edge-case.md)
- [Evaluation Framework](docs/eval.md)

## Prerequisites

- Python `>= 3.11`
- A Groq API key (`GROQ_API_KEY`) for live LLM ranking (optional for offline deterministic fallback and unit tests)

## Setup

1. **Create and activate a virtual environment, then install dependencies:**
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -e ".[dev]"
   ```

2. **Configure environment variables:**
   ```bash
   cp .env.example .env
   ```
   Edit `.env` and set your Groq API key:
   ```env
   LLM_PROVIDER=groq
   LLM_MODEL=openai/gpt-oss-120b
   GROQ_API_KEY=your_groq_api_key_here
   ```

3. **Build the cleaned local restaurant store (Parquet + DuckDB):**
   ```bash
   python scripts/build_dataset.py
   ```

## Running the Application

1. **Start the FastAPI backend:**
   ```bash
   uvicorn src.api.app:app --reload
   ```
   - Health check: `http://localhost:8000/health`
   - Swagger UI: `http://localhost:8000/docs`

2. **Start the React frontend (Bangalore Dining AI light theme, in a separate terminal):**
   ```bash
   cd frontend
   npm install
   npm run dev
   ```
   Open `http://localhost:5173`.

   *(Optional alternative Streamlit UI: `streamlit run src/ui/streamlit_app.py` on `http://localhost:8501`)*

## Testing & Evaluation

- **Run unit and integration tests (offline, zero token cost):**
  ```bash
  pytest
  ```

- **Run the golden-query benchmark against the built DuckDB store:**
  ```bash
  # Deterministic offline mode:
  python scripts/run_eval.py --offline

  # Live Groq evaluation (requires GROQ_API_KEY in .env):
  python scripts/run_eval.py
  ```
