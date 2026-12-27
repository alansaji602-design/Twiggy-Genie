
from fastapi import APIRouter, HTTPException
from backend.app.services.restaurant_service import get_all_restaurants

router = APIRouter(
    prefix="/restaurants",
    tags=["Restaurants"]
)

@router.get("/")
def list_restaurants():
    """Get all restaurants."""
    try:
        restaurants = get_all_restaurants()
        return {
            "total": len(restaurants),
            "restaurants": restaurants
        }
    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=str(error)
        )