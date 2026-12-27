from fastapi import APIRouter, HTTPException, Query
from backend.app.services.search_service import search_restaurants

router = APIRouter(
    prefix="/search",
    tags=["Search"]
)

@router.get("/restaurants")
def search_restaurant_list(
    city: str | None = None,
    cuisine: str | None = None,
    min_rating: float | None = Query(default=None, ge=0, le=5),
    max_price: int | None = Query(default=None, ge=1),
    vegetarian_only: bool = False
):
    try:
        results = search_restaurants(
            city=city,
            cuisine=cuisine,
            min_rating=min_rating,
            max_price=max_price,
            vegetarian_only=vegetarian_only
        )

        return {
            "total": len(results),
            "restaurants": results
        }

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=str(error)
        )