
from fastapi import APIRouter, HTTPException, Depends

from backend.app.models.cart import AddToCartRequest
from backend.app.services.cart_service import add_to_cart, view_cart
from backend.app.internal_auth import verify_internal_api_key


router = APIRouter(
    prefix="/cart",
    tags=["Cart"],
    dependencies=[Depends(verify_internal_api_key)]
)


@router.post("/add")
def add_item(request: AddToCartRequest):
    try:
        item = add_to_cart(
            user_id=request.user_id,
            restaurant_id=request.restaurant_id,
            dish_id=request.dish_id,
            quantity=request.quantity
        )

        return {
            "message": "Item added to cart",
            "item": item
        }

    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error))


@router.get("/{user_id}")
def get_cart(user_id: str):
    return view_cart(user_id)
