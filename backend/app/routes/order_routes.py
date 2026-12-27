
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel

from backend.app.services.order_service import (
    preview_order,
    place_order,
    track_order,
    cancel_order
)

from backend.app.internal_auth import verify_internal_api_key

router = APIRouter(
    prefix="/orders",
    tags=["Orders"],
    dependencies=[Depends(verify_internal_api_key)]
)

class OrderRequest(BaseModel):
    user_id: str

class PlaceOrderRequest(BaseModel):
    user_id: str
    confirmation_id: str

class CancelOrderRequest(BaseModel):
    user_id: str

@router.post("/preview")
def create_order_preview(request: OrderRequest):
    try:
        return preview_order(request.user_id)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))

@router.post("/place")
def create_order(request: PlaceOrderRequest):
    try:
        return place_order(
            request.user_id,
            request.confirmation_id
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))

@router.get("/{order_id}")
def get_order(order_id: str, user_id: str):
    try:
        return track_order(order_id, user_id)
    except ValueError as error:
        raise HTTPException(status_code=404, detail=str(error))

@router.post("/{order_id}/cancel")
def cancel_existing_order(order_id: str, request: CancelOrderRequest):
    try:
        return cancel_order(order_id, request.user_id)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error))