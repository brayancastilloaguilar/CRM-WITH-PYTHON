from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from typing import List, Optional

from backend.core.database import get_db
from backend.core.auth import get_current_user
from backend.models import Sale as SaleModel, Main, Client, Product as ProductModel
from backend.schemas import SaleCreate, Sale, SaleResponse
from backend.core.whatsapp_service import get_whatsapp_service

router = APIRouter()

@router.post("/", response_model=SaleResponse)
def create_sale(
    sale_data: SaleCreate,
    db: Session = Depends(get_db),
    current_user: Main = Depends(get_current_user)
):
    """Registra una nueva venta para el usuario autenticado"""
    # Verificar que el cliente existe y pertenece al usuario
    client = db.query(Client).filter(
        Client.id == sale_data.cliente_id,
        Client.user_id == current_user.id
    ).first()

    if not client:
        raise HTTPException(status_code=404, detail="Cliente no encontrado")

    # Obtener información del producto si existe
    unit_price_for_sale = sale_data.precio_unitario
    investment = None
    profit = None
    
    if sale_data.producto_id:
        product = db.query(ProductModel).filter(
            ProductModel.id == sale_data.producto_id,
            ProductModel.user_id == current_user.id
        ).first()
        if not product:
            raise HTTPException(status_code=404, detail="Producto no encontrado")
        if product.precio_publico is None:
            raise HTTPException(status_code=400, detail="El producto no tiene precio al cliente configurado")

        # Forzar precio de venta al precio cliente del producto
        unit_price_for_sale = float(product.precio_publico)
        unit_investment = float(product.inversion if product.inversion is not None else product.precio)
        investment = unit_investment * sale_data.cantidad
        profit = (unit_price_for_sale - unit_investment) * sale_data.cantidad

    # Verificar total calculado con el precio unitario que corresponde a la venta
    calculated_total = sale_data.cantidad * unit_price_for_sale
    if abs(calculated_total - sale_data.total) > 0.01:
        raise HTTPException(status_code=400, detail="El total no coincide con cantidad * precio cliente")

    sale = SaleModel(
        user_id=current_user.id,
        cliente_id=sale_data.cliente_id,
        producto=sale_data.producto,
        cantidad=sale_data.cantidad,
        precio_unitario=unit_price_for_sale,
        total=calculated_total,
        notas=sale_data.notas
    )

    db.add(sale)
    db.commit()
    db.refresh(sale)

    # Generar link de WhatsApp
    whatsapp_link = None
    try:
        if client.telefono:
            whatsapp_service = get_whatsapp_service()
            whatsapp_link = whatsapp_service.generate_receipt_link(
                client_phone=client.telefono,
                client_name=f"{client.nombre} {client.apellido}",
                product_name=sale_data.producto,
                quantity=sale_data.cantidad,
                unit_price=unit_price_for_sale,
                total=calculated_total,
                investment=investment,
                profit=profit,
                notes=sale_data.notas
            )
    except Exception as e:
        print(f"Error generando link de WhatsApp: {str(e)}")
        # Continuamos sin el link si hay error

    # Construir respuesta con el link
    response_data = {
        **sale.__dict__,
        "whatsapp_link": whatsapp_link
    }
    
    return SaleResponse(**response_data)

@router.get("/", response_model=List[Sale])
def list_sales(
    db: Session = Depends(get_db),
    current_user: Main = Depends(get_current_user)
):
    """Lista ventas: del usuario actual o todas si es super admin"""
    if current_user.is_super_admin:
        # Super admin ve todas las ventas
        sales = db.query(SaleModel).all()
    else:
        # Usuario normal ve solo sus ventas
        sales = db.query(SaleModel).filter(SaleModel.user_id == current_user.id).all()
    return sales