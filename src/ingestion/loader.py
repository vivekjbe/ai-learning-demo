"""Load the Zomato restaurant dataset from Hugging Face or local raw cache."""

from pathlib import Path

import pandas as pd
from datasets import load_dataset


def load_raw_dataset(
    dataset_name: str,
    raw_dir: Path,
    *,
    force_download: bool = False,
) -> pd.DataFrame:
    """Load the raw dataset as a pandas DataFrame, caching locally in raw_dir.

    Falls back to the cached parquet snapshot when present unless force_download is True.
    Raises RuntimeError with an actionable message if offline and no local cache exists.
    """
    raw_dir.mkdir(parents=True, exist_ok=True)
    cached_parquet = raw_dir / "zomato_raw.parquet"

    if cached_parquet.exists() and not force_download:
        return pd.read_parquet(cached_parquet)

    try:
        dataset = load_dataset(dataset_name, split="train", cache_dir=str(raw_dir))
        df = dataset.to_pandas()
    except Exception as exc:
        if cached_parquet.exists():
            return pd.read_parquet(cached_parquet)
        raise RuntimeError(
            f"Failed to load dataset '{dataset_name}' and no local cache was found at "
            f"'{cached_parquet}'. Check network connectivity or provide a cached raw file."
        ) from exc

    df.to_parquet(cached_parquet, index=False)
    return df
