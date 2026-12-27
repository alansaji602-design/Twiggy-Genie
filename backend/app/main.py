
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app.routes.restaurant_routes import router as restaurant_router
from backend.app.routes.dish_routes import router as dish_router
from backend.app.routes.user_routes import router as user_router
from backend.app.routes.search_routes import router as search_router
from backend.app.routes.menu_routes import router as menu_router
from backend.app.routes.cart_routes import router as cart_router
from backend.app.routes.order_routes import router as order_router
from backend.app.routes.mcp_bridge_routes import router as mcp_bridge_router
from backend.app.routes.auth_routes import router as auth_router

app = FastAPI(
    title="Twiggy Commerce API",
    description="Backend for Twiggy AI Food Ordering",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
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