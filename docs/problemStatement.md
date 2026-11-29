# AI-Powered Restaurant Recommendation System (Zomato Use Case)

## Project Overview

Build an AI-powered restaurant recommendation service inspired by Zomato. The system intelligently suggests restaurants based on user preferences by combining structured restaurant data with a Large Language Model (LLM).

---

## Objective

Design and implement an application that:

1. **Takes user preferences** (such as location, budget, cuisine, and ratings).
2. **Uses a real-world dataset** of restaurants.
3. **Leverages an LLM** to generate personalized, human-like recommendations.
4. **Displays clear and useful results** to the user.

---

## Architecture & System Workflow

```mermaid
flowchart LR
    A[Data Ingestion] --> B[User Input]
    B --> C[Integration Layer]
    C --> D[Recommendation Engine]
    D --> E[Output Display]
```

### 1. Data Ingestion

- **Dataset Source:** Zomato Restaurant Recommendation dataset on Hugging Face — [ManikaSaini/zomato-restaurant-recommendation](https://huggingface.co/datasets/ManikaSaini/zomato-restaurant-recommendation)
- **Responsibilities:**
  - Load and preprocess the Zomato dataset.
  - Extract relevant restaurant fields, including:
    - Restaurant name
    - Location
    - Cuisine
    - Cost
    - Rating
    - Other relevant attributes

### 2. User Input

Collect user preferences across the following dimensions:

| Preference | Description / Examples |
| --- | --- |
| **Location** | Target city or area (e.g., Delhi, Bangalore) |
| **Budget** | Price tier (`low`, `medium`, `high`) |
| **Cuisine** | Preferred food style (e.g., Italian, Chinese) |
| **Minimum Rating** | Minimum acceptable restaurant rating threshold |
| **Additional Preferences** | Optional criteria (e.g., family-friendly, quick service) |

### 3. Integration Layer

- Filter and prepare relevant restaurant records from the preprocessed dataset based on the user's input.
- Pass the structured filtered results into an LLM prompt.
- Design a prompt that enables the LLM to reason over the candidate restaurants and rank options effectively.

### 4. Recommendation Engine

Use the LLM to:

- **Rank restaurants** according to how well they match the user's preferences.
- **Provide explanations** detailing why each recommended restaurant fits the user's criteria.
- **Optionally summarize choices** to give the user a high-level overview of the top options.

### 5. Output Display

Present the top recommendations in a clear, user-friendly format containing:

- **Restaurant Name**
- **Cuisine**
- **Rating**
- **Estimated Cost**
- **AI-Generated Explanation**
