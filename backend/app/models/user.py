
from pydantic import BaseModel, Field


class UserProfile(BaseModel):
    name: str
    address: str
    city: str
    diet: str = "any"
    allergens: list[str] = Field(default_factory=list)
    budget: float = 0
