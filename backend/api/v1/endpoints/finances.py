# Placeholder para endpoints
from fastapi import APIRouter

router = APIRouter()

@router.get("/")
def read_finances():
    return {"message": "Finances endpoint"}