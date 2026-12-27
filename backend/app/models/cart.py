from pydantic import BaseModel, Field

class CartItem(BaseModel):
    restaurant_id: str
    dish_id: str
    quantity: int = Field(default=1, ge=1)

class AddToCartRequest(BaseModel):
    user_id: str
    restaurant_id: str
    dish_id: str
    quantity: int = Field(default=1, ge=1)