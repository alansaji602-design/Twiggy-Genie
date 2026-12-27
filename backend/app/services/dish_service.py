
import pandas as pd
from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parents[3]
DISH_FILE = PROJECT_DIR / "dataset" / "dishes.csv"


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
