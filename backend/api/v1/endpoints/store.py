from datetime import timedelta
import secrets

from fastapi import APIRouter, HTTPException, Depends, Request, Response
from sqlalchemy import func
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field

from backend.core.database import get_db
from backend.core.auth import get_current_user
from backend.models import Main, Product, PaymentIntent, StoreOrder
from backend.api.v1.endpoints.payments import (
    _expire_old_pending,
    _sync_recent_spin_emails,
    _build_transfer_concept,
    _utcnow,
)
from backend.core.config import settings

router = APIRouter()

STORE_PAYMENT_COOKIE = "hkrelhr_store_payment_token"
STORE_COOKIE_MAX_AGE_SECONDS = 60 * 60


class StoreCheckoutPayload(BaseModel):
    product_id: int
    quantity: int = Field(default=1, ge=1, le=999)
    full_name: str = Field(min_length=3, max_length=120)
    contact: str = Field(min_length=3, max_length=160)
    chat_id: str = Field(min_length=4, max_length=32)
    notes: str | None = None


@router.get("/owner/dashboard")
def get_owner_store_dashboard(
    current_user: Main = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    orders = db.query(StoreOrder).filter(
        StoreOrder.owner_user_id == current_user.id,
    ).order_by(StoreOrder.created_at.desc()).limit(50).all()

    paid_statuses = ["paid", "fulfilled"]
    totals = db.query(
        func.count(StoreOrder.id).label("total_orders"),
        func.sum(StoreOrder.total_amount).filter(StoreOrder.status.in_(paid_statuses)).label("gross_sales"),
        func.sum(StoreOrder.total_amount).filter(
            StoreOrder.status.in_(paid_statuses),
            StoreOrder.payout_status == "pending",
        ).label("pending_payout"),
        func.sum(StoreOrder.total_amount).filter(
            StoreOrder.status.in_(paid_statuses),
            StoreOrder.payout_status == "paid",
        ).label("paid_out"),
    ).filter(
        StoreOrder.owner_user_id == current_user.id,
    ).first()

    paid_count = db.query(func.count(StoreOrder.id)).filter(
        StoreOrder.owner_user_id == current_user.id,
        StoreOrder.status.in_(paid_statuses),
    ).scalar() or 0

    product_ids = list({order.product_id for order in orders if order.product_id})
    products_map = {}
    if product_ids:
        products = db.query(Product.id, Product.nombre).filter(Product.id.in_(product_ids)).all()
        products_map = {product_id: product_name for product_id, product_name in products}

    return {
        "store": {
            "enabled": bool(current_user.store_enabled),
            "slug": current_user.store_slug,
            "title": current_user.store_title or f"Tienda de {current_user.username}",
            "description": current_user.store_description,
            "suspended_reason": current_user.store_suspended_reason,
            "link": f"/tienda/{current_user.store_slug}" if current_user.store_slug else None,
        },
        "summary": {
            "total_orders": int(totals.total_orders or 0),
            "paid_orders": int(paid_count),
            "gross_sales": round(float(totals.gross_sales or 0.0), 2),
            "pending_payout": round(float(totals.pending_payout or 0.0), 2),
            "paid_out": round(float(totals.paid_out or 0.0), 2),
        },
        "orders": [
            {
                "id": order.id,
                "status": order.status,
                "payout_status": order.payout_status,
                "product_id": order.product_id,
                "product_name": products_map.get(order.product_id),
                "quantity": order.quantity,
                "unit_price": float(order.unit_price or 0.0),
                "total_amount": float(order.total_amount or 0.0),
                "customer_name": order.customer_name,
                "customer_contact": order.customer_contact,
                "notes": order.notes,
                "created_at": order.created_at,
                "paid_at": order.paid_at,
                "payout_paid_at": order.payout_paid_at,
                "fulfilled_at": order.fulfilled_at,
            }
            for order in orders
        ],
    }


@router.get("/{slug}")
def get_public_store(slug: str, db: Session = Depends(get_db)):
    normalized_slug = (slug or "").strip().lower()
    if not normalized_slug:
        raise HTTPException(status_code=404, detail="Tienda no encontrada")

    user = db.query(Main).filter(Main.store_slug == normalized_slug).first()
    if not user:
        raise HTTPException(status_code=404, detail="Tienda no encontrada")

    if user.membership_level != "suprema":
        raise HTTPException(status_code=403, detail="Esta tienda no esta disponible")

    if not user.store_enabled or not user.active or user.banned:
        raise HTTPException(status_code=403, detail="La tienda no esta disponible en este momento")

    products = db.query(Product).filter(
        Product.user_id == user.id,
        Product.activo.is_(True),
    ).order_by(Product.created_at.desc()).all()

    return {
        "store": {
            "owner_username": user.username,
            "slug": user.store_slug,
            "title": user.store_title or f"Tienda de {user.username}",
            "description": user.store_description or "Productos disponibles en esta tienda.",
            "contact_email": user.store_contact_email,
            "membership_level": user.membership_level,
        },
        "products": [
            {
                "id": product.id,
                "nombre": product.nombre,
                "descripcion": product.descripcion,
                "precio_publico": float(product.precio_publico or 0.0),
                "tipo": product.tipo,
            }
            for product in products
            if product.precio_publico is not None
        ],
    }


@router.post("/{slug}/create-order-intent")
def create_store_order_intent(
    slug: str,
    payload: StoreCheckoutPayload,
    response: Response,
    db: Session = Depends(get_db),
):
    _expire_old_pending(db)
    normalized_slug = (slug or "").strip().lower()

    owner = db.query(Main).filter(Main.store_slug == normalized_slug).first()
    if not owner:
        raise HTTPException(status_code=404, detail="Tienda no encontrada")
    if owner.membership_level != "suprema":
        raise HTTPException(status_code=403, detail="Esta tienda no esta habilitada para compras")
    if not owner.store_enabled or not owner.active or owner.banned:
        raise HTTPException(status_code=403, detail="La tienda no esta disponible en este momento")

    product = db.query(Product).filter(
        Product.id == payload.product_id,
        Product.user_id == owner.id,
        Product.activo.is_(True),
    ).first()
    if not product or product.precio_publico is None:
        raise HTTPException(status_code=404, detail="Producto no disponible")

    base_amount = round(float(product.precio_publico) * int(payload.quantity), 2)
    cents = (secrets.randbelow(99) + 1) / 100
    exact_amount = round(base_amount + cents, 2)
    payment_token = secrets.token_urlsafe(24)

    order = StoreOrder(
        owner_user_id=owner.id,
        product_id=product.id,
        quantity=payload.quantity,
        unit_price=float(product.precio_publico),
        total_amount=base_amount,
        customer_name=payload.full_name.strip(),
        customer_contact=payload.contact.strip(),
        customer_chat_id=payload.chat_id.strip(),
        notes=(payload.notes or "").strip() or None,
        status="pending",
    )
    db.add(order)
    db.flush()

    intent = PaymentIntent(
        user_id=None,
        owner_user_id=owner.id,
        store_order_id=order.id,
        purpose="store_order",
        plan_code="store_order",
        plan_label=f"Compra tienda {owner.store_slug}",
        base_amount=base_amount,
        exact_amount=exact_amount,
        full_name=payload.full_name.strip(),
        contact=payload.contact.strip(),
        business_note=(
            f"store_order_id:{order.id}\n"
            f"owner_user:{owner.username}\n"
            f"product:{product.nombre}\n"
            f"qty:{payload.quantity}\n"
            f"chat_id:{payload.chat_id.strip()}"
        ),
        status="pending",
        expires_at=_utcnow() + timedelta(hours=1),
        payment_token=payment_token,
        referral_commission_amount=0.0,
    )
    db.add(intent)
    db.flush()

    order.payment_intent_id = intent.id
    db.commit()

    transfer_account_number = (settings.transfer_account_number or "POR_DEFINIR").strip()
    transfer_bank_name = (settings.transfer_bank_name or "").strip() or None
    transfer_account_holder = (settings.transfer_account_holder or "").strip() or None
    transfer_concept = _build_transfer_concept(intent.payment_token)

    response.set_cookie(
        key=STORE_PAYMENT_COOKIE,
        value=payment_token,
        httponly=True,
        secure=False,
        samesite="lax",
        max_age=STORE_COOKIE_MAX_AGE_SECONDS,
        path="/",
    )

    return {
        "ok": True,
        "order_id": order.id,
        "payment_token": payment_token,
        "status": intent.status,
        "expires_at": intent.expires_at,
        "store": {
            "slug": owner.store_slug,
            "title": owner.store_title or f"Tienda de {owner.username}",
        },
        "product": {
            "id": product.id,
            "nombre": product.nombre,
            "quantity": payload.quantity,
            "unit_price": float(product.precio_publico),
        },
        "base_amount": base_amount,
        "exact_amount": exact_amount,
        "transfer_account_number": transfer_account_number,
        "transfer_bank_name": transfer_bank_name,
        "transfer_account_holder": transfer_account_holder,
        "transfer_concept": transfer_concept,
        "transfer_message": (
            f"Transfiere exactamente ${exact_amount:.2f} MXN para confirmar tu pedido. "
            "Si transfieres otra cantidad, no se validara automaticamente."
        ),
    }


@router.get("/my-order-intent")
def get_store_order_intent_status(request: Request, db: Session = Depends(get_db)):
    _expire_old_pending(db)

    token = request.cookies.get(STORE_PAYMENT_COOKIE)
    if not token:
        return {"has_intent": False}

    _sync_recent_spin_emails(db)

    intent = db.query(PaymentIntent).filter(
        PaymentIntent.payment_token == token,
        PaymentIntent.purpose == "store_order",
    ).first()
    if not intent:
        return {"has_intent": False}

    order = db.query(StoreOrder).filter(StoreOrder.id == intent.store_order_id).first() if intent.store_order_id else None
    product = db.query(Product).filter(Product.id == order.product_id).first() if order else None

    transfer_account_number = (settings.transfer_account_number or "POR_DEFINIR").strip()
    transfer_bank_name = (settings.transfer_bank_name or "").strip() or None
    transfer_account_holder = (settings.transfer_account_holder or "").strip() or None
    transfer_concept = _build_transfer_concept(intent.payment_token)

    return {
        "has_intent": True,
        "status": intent.status,
        "expires_at": intent.expires_at,
        "paid_at": intent.paid_at,
        "exact_amount": float(intent.exact_amount),
        "transfer_account_number": transfer_account_number,
        "transfer_bank_name": transfer_bank_name,
        "transfer_account_holder": transfer_account_holder,
        "transfer_concept": transfer_concept,
        "order": {
            "id": order.id if order else None,
            "status": order.status if order else None,
            "product": product.nombre if product else None,
            "quantity": order.quantity if order else None,
            "total_amount": float(order.total_amount) if order else None,
        },
    }
