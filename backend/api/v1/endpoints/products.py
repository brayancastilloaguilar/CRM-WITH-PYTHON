from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import List

from backend.core.database import get_db
from backend.core.auth import get_current_user
from backend.models import Product as ProductModel, Main
from backend.schemas import ProductCreate, Product

router = APIRouter()

@router.post("/", response_model=Product)
def create_product(
    product_data: ProductCreate,
    db: Session = Depends(get_db),
    current_user: Main = Depends(get_current_user)
):
    """Registra un nuevo producto o servicio para el usuario autenticado"""
    # Verificar que el tipo sea válido
    if product_data.tipo not in ["producto", "servicio"]:
        raise HTTPException(status_code=400, detail="Tipo debe ser 'producto' o 'servicio'")
    if product_data.inversion is None:
        raise HTTPException(status_code=400, detail="La inversion es obligatoria")
    if product_data.precio_publico is None:
        raise HTTPException(status_code=400, detail="El precio al cliente es obligatorio")

    product = ProductModel(
        user_id=current_user.id,
        nombre=product_data.nombre,
        descripcion=product_data.descripcion,
        precio=product_data.precio,
        precio_publico=product_data.precio_publico,
        inversion=product_data.inversion,
        tipo=product_data.tipo,
        activo=product_data.activo
    )

    db.add(product)
    db.commit()
    db.refresh(product)
    return product

@router.get("/", response_model=List[Product])
def list_products(
    tipo: str = None,
    activo: bool = None,
    db: Session = Depends(get_db),
    current_user: Main = Depends(get_current_user)
):
    """Lista productos: del usuario actual o todos si es super admin"""
    if current_user.is_super_admin:
        # Super admin ve todos los productos
        query = db.query(ProductModel)
    else:
        # Usuario normal ve solo sus productos
        query = db.query(ProductModel).filter(ProductModel.user_id == current_user.id)

    if tipo:
        query = query.filter(ProductModel.tipo == tipo)
    if activo is not None:
        query = query.filter(ProductModel.activo == activo)

    products = query.all()
    return products

@router.get("/{product_id}", response_model=Product)
def get_product(
    product_id: int,
    db: Session = Depends(get_db),
    current_user: Main = Depends(get_current_user)
):
    """Obtiene un producto específico por ID"""
    query = db.query(ProductModel).filter(ProductModel.id == product_id)
    if not current_user.is_super_admin:
        query = query.filter(ProductModel.user_id == current_user.id)

    product = query.first()
    if not product:
        raise HTTPException(status_code=404, detail="Producto no encontrado")

    return product

@router.put("/{product_id}", response_model=Product)
def update_product(
    product_id: int,
    product_data: ProductCreate,
    db: Session = Depends(get_db),
    current_user: Main = Depends(get_current_user)
):
    """Actualiza un producto específico"""
    # Verificar que el tipo sea válido
    if product_data.tipo not in ["producto", "servicio"]:
        raise HTTPException(status_code=400, detail="Tipo debe ser 'producto' o 'servicio'")
    if product_data.inversion is None:
        raise HTTPException(status_code=400, detail="La inversion es obligatoria")
    if product_data.precio_publico is None:
        raise HTTPException(status_code=400, detail="El precio al cliente es obligatorio")

    query = db.query(ProductModel).filter(ProductModel.id == product_id)
    if not current_user.is_super_admin:
        query = query.filter(ProductModel.user_id == current_user.id)

    product = query.first()

    if not product:
        raise HTTPException(status_code=404, detail="Producto no encontrado")

    # Actualizar campos
    product.nombre = product_data.nombre
    product.descripcion = product_data.descripcion
    product.precio = product_data.precio
    product.precio_publico = product_data.precio_publico
    product.inversion = product_data.inversion
    product.tipo = product_data.tipo
    product.activo = product_data.activo

    db.commit()
    db.refresh(product)
    return product

@router.delete("/{product_id}")
def delete_product(
    product_id: int,
    db: Session = Depends(get_db),
    current_user: Main = Depends(get_current_user)
):
    """Elimina un producto específico"""
    query = db.query(ProductModel).filter(ProductModel.id == product_id)
    if not current_user.is_super_admin:
        query = query.filter(ProductModel.user_id == current_user.id)

    product = query.first()

    if not product:
        raise HTTPException(status_code=404, detail="Producto no encontrado")

    db.delete(product)
    db.commit()
    return {"message": "Producto eliminado exitosamente"}