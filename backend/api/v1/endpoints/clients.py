from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session
from typing import List

from backend.core.database import get_db
from backend.core.auth import get_current_user
from backend.models import Client as ClientModel, Main
from backend.schemas import ClientCreate, Client

router = APIRouter()

@router.post("/", response_model=Client)
def create_client(
    client_data: ClientCreate,
    db: Session = Depends(get_db),
    current_user: Main = Depends(get_current_user)
):
    """Registra un nuevo cliente para el usuario autenticado"""
    # Verificar si el email ya existe
    db_client = db.query(ClientModel).filter(ClientModel.email == client_data.email).first()
    if db_client:
        raise HTTPException(status_code=400, detail="Email already registered")

    client = ClientModel(
        user_id=current_user.id,
        nombre=client_data.nombre,
        apellido=client_data.apellido,
        email=client_data.email,
        telefono=client_data.telefono
    )

    db.add(client)
    db.commit()
    db.refresh(client)
    return client

@router.get("/", response_model=List[Client])
def list_clients(
    db: Session = Depends(get_db),
    current_user: Main = Depends(get_current_user)
):
    """Lista los clientes: del usuario actual o todos si es super admin"""
    if current_user.is_super_admin:
        # Super admin ve todos los clientes
        clients = db.query(ClientModel).all()
    else:
        # Usuario normal ve solo sus clientes
        clients = db.query(ClientModel).filter(ClientModel.user_id == current_user.id).all()
    return clients

@router.delete("/{client_id}")
def delete_client(
    client_id: int,
    db: Session = Depends(get_db),
    current_user: Main = Depends(get_current_user)
):
    """Elimina un cliente específico"""
    query = db.query(ClientModel).filter(ClientModel.id == client_id)
    if not current_user.is_super_admin:
        query = query.filter(ClientModel.user_id == current_user.id)

    client = query.first()
    if not client:
        raise HTTPException(status_code=404, detail="Cliente no encontrado")

    db.delete(client)
    db.commit()
    return {"message": "Cliente eliminado exitosamente"}
