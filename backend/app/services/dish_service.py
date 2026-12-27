
import os
import pandas as pd
from pathlib import Path


def _resolve_dish_file() -> Path:
    env_dir = os.getenv("TWIGGY_DATASET_DIR")
    candidates = []
    if env_dir:
        candidates.append(Path(env_dir) / "dishes.csv")
    # Repo-root dataset/ (local dev) and backend/dataset/ (Vercel backend service)
    service_dir = Path(__file__).resolve()
    candidates.append(service_dir.parents[3] / "dataset" / "dishes.csv")
    candidates.append(service_dir.parents[2] / "dataset" / "dishes.csv")
    for path in candidates:
        if path.exists():
            return path
    return candidates[0]


DISH_FILE = _resolve_dish_file()


def load_dishes():
    if not DISH_FILE.exists():
        raise FileNotFoundError(
            f"Dish dataset not found: {DISH_FILE}"
        )

    dishes = pd.read_csv(DISH_FILE)

    # Convert empty CSV values (NaN) to None for JSON compatibility
    dishes = dishes.astype(object).where(pd.notna(dishes), None)

    return dishes.to_dict(orient="records")


def get_all_dishes():
    return load_dishes()
