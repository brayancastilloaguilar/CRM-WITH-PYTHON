from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .api.v1.api import api_router
from .core.database import Base, engine
from .core.migrations import run_migrations
from .core.telegram_service import telegram_service

# Crear las tablas
Base.metadata.create_all(bind=engine)
run_migrations()

FRONTEND_DIR = Path("frontend/public")

app = FastAPI(
    title="HKRELHR API",
    description="Sistema de gestiГіn de usuarios con autenticaciГіn JWT",
    version="1.0.0",
)


@app.on_event("startup")
async def startup_event():
    await telegram_service.initialize()


@app.on_event("shutdown")
async def shutdown_event():
    await telegram_service.stop()

# Incluir rutas API primero
app.include_router(api_router, prefix="/api/v1")


@app.get("/")
def read_root():
    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/login")
def login_page():
    return FileResponse(FRONTEND_DIR / "login.html")


@app.get("/contratar")
def contratar_page():
    return FileResponse(FRONTEND_DIR / "contratar.html")


@app.get("/dashboard")
def dashboard_page():
    return FileResponse(FRONTEND_DIR / "dashboard.html")


@app.get("/tienda/{slug}")
def public_store_page(slug: str):
    return FileResponse(FRONTEND_DIR / "store.html")


@app.get("/health")
def health_check():
    return {"status": "healthy"}


# Montar archivos estГЎticos del frontend despuГ©s de las rutas explГ­citas
app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
