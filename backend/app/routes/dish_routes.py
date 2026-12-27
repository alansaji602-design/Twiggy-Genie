
from fastapi import APIRouter, HTTPException
from backend.app.services.dish_service import get_all_dishes

router = APIRouter(
    prefix="/dishes",
    tags=["Dishes"]
)

@router.get("/")
def list_dishes():
    """Get all dishes."""
    try:
        dishes = get_all_dishes()
        return {
            "total": len(dishes),
            "dishes": dishes
        }
    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=str(error)
        )