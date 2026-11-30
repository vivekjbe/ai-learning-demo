"""CLI script to run Stage 1 data ingestion, cleaning, and DuckDB/Parquet build."""

import argparse
import sys

from src.config.settings import get_settings
from src.ingestion.cleaner import clean_and_deduplicate
from src.ingestion.loader import load_raw_dataset
from src.ingestion.store import RestaurantStore, save_dataset


def build_dataset(*, force_download: bool = False) -> int:
    """Execute the full ingestion pipeline and print summary metrics."""
    settings = get_settings()

    print(f"Loading raw dataset '{settings.hf_dataset_name}'...")
    raw_df = load_raw_dataset(
        settings.hf_dataset_name,
        settings.data_raw_dir,
        force_download=force_download,
    )

    print("Cleaning, normalizing, and deduplicating records...")
    cleaned_df, stats = clean_and_deduplicate(raw_df, settings)

    print(f"Saving Parquet to '{settings.data_processed_path}' and DuckDB to '{settings.db_path}'...")
    save_dataset(cleaned_df, settings.data_processed_path, settings.db_path)

    store = RestaurantStore(settings.db_path)
    print("\n--- Ingestion Summary ---")
    print(f"Raw rows loaded:      {stats.raw_rows}")
    print(f"Deduplicated rows:    {stats.cleaned_rows}")
    print(f"Duplicates merged:    {stats.duplicates_merged}")
    print(f"Null ratings:         {stats.null_ratings}")
    print(f"Null costs:           {stats.null_costs}")
    print(f"Store ready:          {store.is_ready()} ({store.count()} rows)")
    if not store.is_ready() or store.count() == 0:
        raise RuntimeError(f"Dataset build failed: '{settings.db_path}' is not ready or empty.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the cleaned Zomato restaurant store.")
    parser.add_argument(
        "--force-download",
        action="store_true",
        help="Re-download raw dataset from Hugging Face even if cached locally.",
    )
    args = parser.parse_args()
    return build_dataset(force_download=args.force_download)


if __name__ == "__main__":
    sys.exit(main())
