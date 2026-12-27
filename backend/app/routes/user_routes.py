
from fastapi import APIRouter
from backend.app.models.user import UserProfile

router = APIRouter(
    prefix="/users",
    tags=["Users"]
)

# Temporary in-memory user storage
users = {}

@router.post("/profile")
def create_user_profile(profile: UserProfile):

    user_id = f"U{len(users) + 1:03d}"

    users[user_id] = profile.model_dump()

    return {
        "message": "User profile created successfully",
        "user_id": user_id,
        "profile": users[user_id]
    }

@router.get("/{user_id}")
def get_user_profile(user_id: str):

    if user_id not in users:
        return {
            "error": "User not found"
        }

    return {
        "user_id": user_id,
        "profile": users[user_id]
    }