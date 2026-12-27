
import os
import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# Support running as both `app.main:app` (Vercel / cwd=backend) and `backend.app.main:app` (cwd=repo root)
_BACKEND_DIR = str(Path(__file__).resolve().parents[1])
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

from app.routes.restaurant_routes import router as restaurant_router
from app.routes.dish_routes import router as dish_router
from app.routes.user_routes import router as user_router
from app.routes.search_routes import router as search_router
from app.routes.menu_routes import router as menu_router
from app.routes.cart_routes import router as cart_router
from app.routes.order_routes import router as order_router
from app.routes.mcp_bridge_routes import router as mcp_bridge_router
from app.routes.auth_routes import router as auth_router
from app.routes.genie_routes import router as genie_router

app = FastAPI(
    title="Twiggy Commerce API",
    description="Backend for Twiggy AI Food Ordering",
    version="1.0.0"
)

_allowed_origins_env = os.getenv("ALLOWED_ORIGINS", "http://localhost:5173")
ALLOWED_ORIGINS = [
    origin.strip()
    for origin in _allowed_origins_env.split(",")
    if origin.strip() and origin.strip() != "*"
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def home():
    return {
        "message": "Welcome to Twiggy!",
        "status": "running"
    }

@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "service": "Twiggy Backend"
    }

app.include_router(restaurant_router)
app.include_router(dish_router)
app.include_router(user_router)
app.include_router(search_router)
app.include_router(menu_router)
app.include_router(cart_router)
app.include_router(order_router)
app.include_router(mcp_bridge_router)
app.include_router(auth_router)
app.include_router(genie_router)