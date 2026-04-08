from fastapi import APIRouter

from .endpoints import users, clients, finances, dashboard, sales, products, security, sessions, payments, admin, store

api_router = APIRouter()
api_router.include_router(users.router, prefix="/users", tags=["users"])
api_router.include_router(clients.router, prefix="/clients", tags=["clients"])
api_router.include_router(products.router, prefix="/products", tags=["products"])
api_router.include_router(finances.router, prefix="/finances", tags=["finances"])
api_router.include_router(dashboard.router, prefix="/dashboard", tags=["dashboard"])
api_router.include_router(sales.router, prefix="/sales", tags=["sales"])
api_router.include_router(security.router, prefix="/security", tags=["security"])
api_router.include_router(sessions.router, prefix="/sessions", tags=["sessions"])
api_router.include_router(payments.router, prefix="/payments", tags=["payments"])
api_router.include_router(admin.router, prefix="/admin", tags=["admin"])
api_router.include_router(store.router, prefix="/store", tags=["store"])