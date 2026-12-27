
import pandas as pd
from pathlib import Path

# Find the main Twiggy project folder
PROJECT_DIR = Path(__file__).resolve().parents[3]

# Dataset location
RESTAURANT_FILE = PROJECT_DIR / "dataset" / "restaurants.csv"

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