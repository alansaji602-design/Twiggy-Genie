
import os
import pandas as pd
from pathlib import Path


def _resolve_restaurant_file() -> Path:
    env_dir = os.getenv("TWIGGY_DATASET_DIR")
    candidates = []
    if env_dir:
        candidates.append(Path(env_dir) / "restaurants.csv")
    # Repo-root dataset/ (local dev) and backend/dataset/ (Vercel backend service)
    service_dir = Path(__file__).resolve()
    candidates.append(service_dir.parents[3] / "dataset" / "restaurants.csv")
    candidates.append(service_dir.parents[2] / "dataset" / "restaurants.csv")
    for path in candidates:
        if path.exists():
            return path
    return candidates[0]


# Dataset location
RESTAURANT_FILE = _resolve_restaurant_file()

def load_restaurants():
    """Load all restaurants from the CSV dataset."""
    if not RESTAURANT_FILE.exists():
        raise FileNotFoundError(
            f"Restaurant dataset not found: {RESTAURANT_FILE}"
        )

    restaurants = pd.read_csv(RESTAURANT_FILE)

    return restaurants.to_dict(orient="records")

def get_all_restaurants():
    """Return all available restaurant records."""
    return load_restaurants()