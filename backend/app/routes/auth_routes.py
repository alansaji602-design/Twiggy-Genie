
from fastapi import APIRouter, HTTPException, status

from backend.app.models.auth import (
    RegisterRequest,
    LoginRequest,
    TokenResponse
)

from backend.app.services.auth_service import (
    register_user,
    authenticate_user,
    create_access_token
)

router = APIRouter(
    prefix="/auth",
    tags=["Authentication"]
)


@router.post("/register")
def register(request: RegisterRequest):
    try:
        user = register_user(
            request.email,
            request.password
        )

        return {
            "message": "Account created successfully",
            **user
        }

    except ValueError as error:
        raise HTTPException(
            status_code=409,
            detail=str(error)
        )


@router.post("/login", response_model=TokenResponse)
def login(request: LoginRequest):
    user = authenticate_user(
        request.email,
        request.password
    )

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password"
        )

    token = create_access_token(user["user_id"])

    return {
        "access_token": token,
        "token_type": "bearer",
        "user_id": user["user_id"]
    }
