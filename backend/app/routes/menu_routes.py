from fastapi import APIRouter, HTTPException
from backend.app.services.menu_service import get_restaurant_menu

router = APIRouter(
    prefix="/restaurants",
    tags=["Menus"]
)

@router.get("/{restaurant_id}/menu")
def get_menu(restaurant_id: str):

    try:
        menu = get_restaurant_menu(restaurant_id)

        return {
            "restaurant_id": restaurant_id,
            "total_dishes": len(menu),
            "menu": menu
        }

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=str(error)
        )