from datetime import datetime, timedelta, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import String, cast, func, or_
from sqlalchemy.orm import Session

from backend.core.auth import get_current_user, get_password_hash
from backend.core.config import settings
from backend.core.database import get_db
from backend.core.telegram_service import telegram_service
from backend.core.plan_config import MEMBERSHIP_PLANS
from backend.models import Main, PaymentIntent, SecurityLog, StoreOrder, Product

router = APIRouter()


class AdminUserUpdate(BaseModel):
    username: Optional[str] = None
    tlg_id: Optional[int] = None
    telegram_chat_id: Optional[str] = None
    active: Optional[bool] = None
    banned: Optional[bool] = None
    ban_reason: Optional[str] = None
    membership_level: Optional[str] = None
    membership_expires_at: Optional[datetime] = None
    ally_id: Optional[str] = None
    is_super_admin: Optional[bool] = None
    password: Optional[str] = Field(default=None, min_length=6)
    store_enabled: Optional[bool] = None
    store_slug: Optional[str] = None
    store_title: Optional[str] = None
    store_description: Optional[str] = None
    store_contact_email: Optional[str] = None
    store_app_password: Optional[str] = None
    store_suspended_reason: Optional[str] = None


class AdminPasswordReset(BaseModel):
    new_password: str = Field(min_length=6)
    reason: Optional[str] = None


class AdminMembershipCreate(BaseModel):
    username: str = Field(min_length=3, max_length=60)
    password: str = Field(min_length=6, max_length=128)
    tlg_id: Optional[int] = None
    telegram_chat_id: Optional[str] = None
    membership_level: str = Field(default="mensual", min_length=3, max_length=20)
    duration_days: Optional[int] = Field(default=None, ge=1, le=365)
    membership_expires_at: Optional[datetime] = None
    ally_id: Optional[str] = None
    active: bool = True
    banned: bool = False
    store_enabled: bool = False
    store_slug: Optional[str] = None
    store_title: Optional[str] = None
    store_description: Optional[str] = None
    store_contact_email: Optional[str] = None
    store_app_password: Optional[str] = None


class AdminNotificationSend(BaseModel):
    message: str = Field(min_length=3, max_length=1200)
    target_type: Literal["single", "all", "active", "inactive", "expiring_24h"] = "active"
    user_id: Optional[int] = None


class AdminStorePayoutUpdate(BaseModel):
    payout_status: Literal["pending", "paid"]


class SecurityLogResponse(BaseModel):
    id: int
    user_id: int
    event_type: str
    description: str
    ip_address: Optional[str]
    user_agent: Optional[str]
    timestamp: datetime


class SecurityLogsPageResponse(BaseModel):
    items: list[SecurityLogResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


# Obtiene días desde la configuración centralizada de planes
MEMBERSHIP_DAYS = {code: plan["days"] for code, plan in MEMBERSHIP_PLANS.items()}


def _empty_membership_period_data() -> dict:
    return {
        "ingresos": 0.0,
        "egresos": 0.0,
        "balance": 0.0,
        "clientes": 0,
        "_client_keys": set(),
    }


def _add_membership_period_values(target: dict, ingresos: float, egresos: float, client_key: str | None) -> None:
    target["ingresos"] += ingresos
    target["egresos"] += egresos
    target["balance"] = target["ingresos"] - target["egresos"]
    if client_key:
        target["_client_keys"].add(client_key)
        target["clientes"] = len(target["_client_keys"])


def _finalize_membership_periods(periodos: dict) -> dict:
    finalized = {}
    for key, values in periodos.items():
        finalized[key] = {
            "ingresos": round(float(values["ingresos"]), 2),
            "egresos": round(float(values["egresos"]), 2),
            "balance": round(float(values["balance"]), 2),
            "clientes": int(values["clientes"]),
        }
    return finalized


def _compute_membership_periods(db: Session) -> dict:
    today = datetime.now(timezone.utc).date()
    paid_statuses = ["paid", "consumed"]
    rows = db.query(
        PaymentIntent.base_amount,
        PaymentIntent.referral_commission_amount,
        PaymentIntent.contact,
        PaymentIntent.paid_at,
        PaymentIntent.created_at,
    ).filter(
        PaymentIntent.status.in_(paid_statuses),
        PaymentIntent.purpose == "membership",
    ).all()

    periodos = {
        "dia_actual": _empty_membership_period_data(),
        "semana_1": _empty_membership_period_data(),
        "semana_2": _empty_membership_period_data(),
        "semana_3": _empty_membership_period_data(),
        "mes_actual": _empty_membership_period_data(),
        "anio_actual": _empty_membership_period_data(),
    }

    for row in rows:
        source_date = row.paid_at or row.created_at
        if not source_date:
            continue

        if source_date.tzinfo is None:
            source_date = source_date.replace(tzinfo=timezone.utc)

        event_date = source_date.date()
        ingresos = float(row.base_amount or 0.0)
        egresos = float(row.referral_commission_amount or 0.0)
        client_key = (row.contact or "").strip().lower() or None

        if event_date == today:
            _add_membership_period_values(periodos["dia_actual"], ingresos, egresos, client_key)

        if event_date.year == today.year and event_date.month == today.month:
            week_of_month = ((event_date.day - 1) // 7) + 1
            if week_of_month == 1:
                _add_membership_period_values(periodos["semana_1"], ingresos, egresos, client_key)
            elif week_of_month == 2:
                _add_membership_period_values(periodos["semana_2"], ingresos, egresos, client_key)
            elif week_of_month == 3:
                _add_membership_period_values(periodos["semana_3"], ingresos, egresos, client_key)

            _add_membership_period_values(periodos["mes_actual"], ingresos, egresos, client_key)

        if event_date.year == today.year:
            _add_membership_period_values(periodos["anio_actual"], ingresos, egresos, client_key)

    return _finalize_membership_periods(periodos)


def _require_superadmin(current_user: Main) -> None:
    if not current_user.is_super_admin:
        raise HTTPException(status_code=403, detail="Solo superadmin")


def _paginate(page: int, page_size: int):
    safe_page = max(1, page)
    safe_size = min(max(1, page_size), 100)
    offset = (safe_page - 1) * safe_size
    return safe_page, safe_size, offset


async def _notify_user_action(user: Main, message: str) -> None:
    chat_id = user.telegram_chat_id or user.tlg_id
    if not chat_id:
        return
    text = f"🔔 *Notificacion del sistema*\n\nUsuario: `{user.username}`\n{message}"
    await telegram_service.send_text_message(str(chat_id), text)


def _normalize_text(value: Optional[str]) -> str:
    return (value or "").strip()


def _normalize_store_slug(value: Optional[str]) -> Optional[str]:
    raw = _normalize_text(value).lower()
    if not raw:
        return None
    normalized = "".join(ch if ch.isalnum() or ch == '-' else '-' for ch in raw)
    while '--' in normalized:
        normalized = normalized.replace('--', '-')
    normalized = normalized.strip('-')
    return normalized or None


def _generate_unique_store_slug(db: Session, base_slug: str, exclude_user_id: Optional[int] = None) -> str:
    candidate = base_slug
    suffix = 2

    while True:
        query = db.query(Main).filter(Main.store_slug == candidate)
        if exclude_user_id is not None:
            query = query.filter(Main.id != exclude_user_id)

        if not query.first():
            return candidate

        candidate = f"{base_slug}-{suffix}"
        suffix += 1


def _to_utc_if_needed(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def _resolve_membership_expiration(level: str, expires_at: Optional[datetime], duration_days: Optional[int]) -> Optional[datetime]:
    level_key = _normalize_text(level).lower()
    if level_key == "admin":
        return None

    if expires_at:
        return _to_utc_if_needed(expires_at)

    days = duration_days or MEMBERSHIP_DAYS.get(level_key, 30)
    return datetime.now(timezone.utc) + timedelta(days=days)


@router.get("/overview")
def admin_overview(current_user: Main = Depends(get_current_user), db: Session = Depends(get_db)):
    _require_superadmin(current_user)

    users_total = db.query(Main).count()
    users_active = db.query(Main).filter(Main.active.is_(True)).count()
    users_banned = db.query(Main).filter(Main.banned.is_(True)).count()
    users_superadmins = db.query(Main).filter(Main.is_super_admin.is_(True)).count()

    membership_payments = db.query(PaymentIntent).filter(PaymentIntent.purpose == "membership")
    payment_total = membership_payments.count()
    payment_pending = membership_payments.filter(PaymentIntent.status == "pending").count()
    payment_paid = membership_payments.filter(PaymentIntent.status == "paid").count()
    payment_consumed = membership_payments.filter(PaymentIntent.status == "consumed").count()
    payment_expired = membership_payments.filter(PaymentIntent.status == "expired").count()

    total_base = membership_payments.with_entities(func.sum(PaymentIntent.base_amount)).scalar() or 0.0
    total_exact = membership_payments.with_entities(func.sum(PaymentIntent.exact_amount)).scalar() or 0.0
    paid_statuses = ["paid", "consumed"]

    # Revenue should use plan base amount (real membership price), not randomized cents.
    memberships_ingresos = db.query(func.sum(PaymentIntent.base_amount)).filter(
        PaymentIntent.status.in_(paid_statuses),
        PaymentIntent.purpose == "membership",
    ).scalar() or 0.0

    memberships_egresos = db.query(func.sum(PaymentIntent.referral_commission_amount)).filter(
        PaymentIntent.status.in_(paid_statuses),
        PaymentIntent.purpose == "membership",
    ).scalar() or 0.0

    memberships_clientes = db.query(func.count(func.distinct(PaymentIntent.contact))).filter(
        PaymentIntent.status.in_(paid_statuses),
        PaymentIntent.purpose == "membership",
    ).scalar() or 0

    total_referral_paid = float(memberships_egresos)
    memberships_balance = float(memberships_ingresos) - float(memberships_egresos)
    memberships_periodos = _compute_membership_periods(db)

    return {
        "memberships": {
            "total_ingresos": float(memberships_ingresos),
            "total_egresos": float(memberships_egresos),
            "total_balance": float(memberships_balance),
            "total_clientes": int(memberships_clientes),
            "periodos": memberships_periodos,
        },
        "users": {
            "total": users_total,
            "active": users_active,
            "banned": users_banned,
            "superadmins": users_superadmins,
        },
        "payments": {
            "total": payment_total,
            "pending": payment_pending,
            "paid": payment_paid,
            "consumed": payment_consumed,
            "expired": payment_expired,
            "total_base_amount": float(total_base),
            "total_exact_amount": float(total_exact),
            "total_referral_commission": float(total_referral_paid),
        },
        "server_time": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/users")
def admin_users(
    q: str = "",
    page: int = 1,
    page_size: int = 20,
    current_user: Main = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_superadmin(current_user)

    safe_page, safe_size, offset = _paginate(page, page_size)
    query = db.query(Main)

    q_text = _normalize_text(q)
    if q_text:
        clauses = [
            Main.username.ilike(f"%{q_text}%"),
            Main.ally_id.ilike(f"%{q_text}%"),
            cast(Main.tlg_id, String).ilike(f"%{q_text}%"),
        ]
        if q_text.isdigit():
            clauses.append(Main.tlg_id == int(q_text))
        query = query.filter(or_(*clauses))

    total = query.count()
    users = query.order_by(Main.created_at.desc()).offset(offset).limit(safe_size).all()

    return {
        "items": [
            {
                "id": user.id,
                "username": user.username,
                "tlg_id": user.tlg_id,
                "membership_level": user.membership_level,
                "membership_expires_at": user.membership_expires_at,
                "ally_id": user.ally_id,
                "active": user.active,
                "banned": user.banned,
                "is_super_admin": user.is_super_admin,
                "store_enabled": user.store_enabled,
                "store_slug": user.store_slug,
                "store_title": user.store_title,
                "created_at": user.created_at,
                "last_activity": user.last_activity,
            }
            for user in users
        ],
        "meta": {
            "page": safe_page,
            "page_size": safe_size,
            "total": total,
            "total_pages": max(1, (total + safe_size - 1) // safe_size),
        },
    }


@router.get("/users/{user_id}")
def admin_user_detail(
    user_id: int,
    current_user: Main = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_superadmin(current_user)

    user = db.query(Main).filter(Main.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")

    user_payments = db.query(PaymentIntent).filter(PaymentIntent.user_id == user.id).order_by(PaymentIntent.created_at.desc()).limit(20).all()
    referral_rows = db.query(PaymentIntent).filter(
        PaymentIntent.referral_user_id == user.id,
        PaymentIntent.status.in_(["paid", "consumed"]),
        PaymentIntent.purpose == "membership",
    ).all()

    total_referral_earned = round(sum(float(p.referral_commission_amount or 0.0) for p in referral_rows), 2)
    total_referral_paid = round(
        sum(float(p.referral_commission_amount or 0.0) for p in referral_rows if getattr(p, "referral_commission_paid", False)),
        2,
    )
    pending_referral_payout = round(max(total_referral_earned - total_referral_paid, 0.0), 2)

    return {
        "id": user.id,
        "username": user.username,
        "tlg_id": user.tlg_id,
        "telegram_chat_id": user.telegram_chat_id,
        "membership_level": user.membership_level,
        "membership_expires_at": user.membership_expires_at,
        "ally_id": user.ally_id,
        "active": user.active,
        "banned": user.banned,
        "is_super_admin": user.is_super_admin,
        "store_enabled": user.store_enabled,
        "store_slug": user.store_slug,
        "store_title": user.store_title,
        "store_description": user.store_description,
        "store_contact_email": user.store_contact_email,
        "store_app_password": user.store_app_password,
        "store_suspended_reason": user.store_suspended_reason,
        "created_at": user.created_at,
        "last_activity": user.last_activity,
        "payments": [
            {
                "id": p.id,
                "status": p.status,
                "plan_label": p.plan_label,
                "exact_amount": float(p.exact_amount),
                "referral_commission_amount": float(p.referral_commission_amount or 0.0),
                "referral_commission_paid": bool(getattr(p, "referral_commission_paid", False)),
                "created_at": p.created_at,
                "paid_at": p.paid_at,
            }
            for p in user_payments
        ],
        "referral_summary": {
            "total_earned": total_referral_earned,
            "total_paid": total_referral_paid,
            "pending_payout": pending_referral_payout,
            "paid_referrals": len(referral_rows),
        },
    }


@router.patch("/users/{user_id}")
async def admin_update_user(
    user_id: int,
    payload: AdminUserUpdate,
    current_user: Main = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_superadmin(current_user)

    user = db.query(Main).filter(Main.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")

    if payload.is_super_admin is False and user.id == current_user.id:
        raise HTTPException(status_code=400, detail="No puedes quitarte superadmin a ti mismo")

    updates = payload.model_dump(exclude_unset=True)
    ban_reason = _normalize_text(payload.ban_reason)

    if "username" in updates:
        updates["username"] = _normalize_text(updates["username"])
        if updates["username"] and db.query(Main).filter(Main.username == updates["username"], Main.id != user.id).first():
            raise HTTPException(status_code=400, detail="Username ya existe")

    if "tlg_id" in updates and updates["tlg_id"] is not None:
        if db.query(Main).filter(Main.tlg_id == updates["tlg_id"], Main.id != user.id).first():
            raise HTTPException(status_code=400, detail="Telegram ID ya registrado")

    if "store_slug" in updates:
        updates["store_slug"] = _normalize_store_slug(updates.get("store_slug"))
        if updates["store_slug"] and db.query(Main).filter(Main.store_slug == updates["store_slug"], Main.id != user.id).first():
            raise HTTPException(status_code=400, detail="Slug de tienda ya existe")

    if "membership_level" in updates:
        updates["membership_level"] = _normalize_text(updates["membership_level"]).lower() or user.membership_level

    target_membership = updates.get("membership_level", user.membership_level)
    if target_membership == "suprema" and "store_enabled" not in updates:
        updates["store_enabled"] = True
    elif target_membership != "suprema":
        updates["store_enabled"] = False

    if updates.get("store_enabled") and target_membership != "suprema":
        raise HTTPException(status_code=400, detail="Solo usuarios con plan suprema pueden tener tienda activa")

    if updates.get("store_enabled") and not (updates.get("store_slug") or user.store_slug):
        base_slug = _normalize_store_slug(updates.get("username") or user.username) or "tienda"
        updates["store_slug"] = _generate_unique_store_slug(db, base_slug, exclude_user_id=user.id)

    if updates.get("store_enabled") and not (updates.get("store_slug") or user.store_slug):
        raise HTTPException(status_code=400, detail="Debes definir slug de tienda para activarla")

    old_active = user.active
    old_banned = user.banned
    old_level = user.membership_level
    old_superadmin = user.is_super_admin

    for field, value in updates.items():
        if field == "ban_reason":
            continue
        if field == "password":
            user.password_hash = get_password_hash(value)
            continue
        setattr(user, field, value)

    db.add(SecurityLog(
        user_id=current_user.id,
        event_type="admin_user_update",
        description=f"Admin {current_user.username} actualizo usuario {user.username} (id={user.id})",
        ip_address=None,
        user_agent="superadmin-panel",
    ))

    db.commit()
    db.refresh(user)

    if old_banned != user.banned:
        reason_text = f" Razon: {ban_reason}" if (user.banned and ban_reason) else ""
        await _notify_user_action(user, f"Has sido {'baneado' if user.banned else 'desbaneado'} por superadmin.{reason_text}")
    if old_active != user.active:
        await _notify_user_action(user, f"Tu cuenta ha sido {'activada' if user.active else 'desactivada'} por superadmin.")
    if old_level != user.membership_level:
        await _notify_user_action(user, f"Tu membresia fue cambiada a {user.membership_level} por superadmin.")
    if old_superadmin != user.is_super_admin:
        await _notify_user_action(user, f"Permiso superadmin {'otorgado' if user.is_super_admin else 'retirado'}.")

    return {
        "ok": True,
        "user": {
            "id": user.id,
            "username": user.username,
            "active": user.active,
            "banned": user.banned,
            "membership_level": user.membership_level,
            "membership_expires_at": user.membership_expires_at,
            "is_super_admin": user.is_super_admin,
            "ally_id": user.ally_id,
            "store_enabled": user.store_enabled,
            "store_slug": user.store_slug,
        },
    }


@router.post("/users/{user_id}/reset-password")
async def admin_reset_user_password(
    user_id: int,
    payload: AdminPasswordReset,
    current_user: Main = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_superadmin(current_user)

    user = db.query(Main).filter(Main.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")

    user.password_hash = get_password_hash(payload.new_password)
    db.add(SecurityLog(
        user_id=current_user.id,
        event_type="admin_password_reset",
        description=f"Admin {current_user.username} restablecio password de {user.username}",
        ip_address=None,
        user_agent="superadmin-panel",
    ))
    db.commit()

    reason = _normalize_text(payload.reason)
    extra = f" Motivo: {reason}" if reason else ""
    await _notify_user_action(user, f"Tu contraseña fue restablecida por superadmin.{extra}")

    return {"ok": True}


@router.delete("/users/{user_id}")
async def admin_delete_user(
    user_id: int,
    current_user: Main = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Elimina un usuario y todos sus datos relacionados"""
    _require_superadmin(current_user)

    if user_id == current_user.id:
        raise HTTPException(status_code=403, detail="No puedes eliminar tu propia cuenta")

    user = db.query(Main).filter(Main.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")

    username = user.username
    
    # Registrar en log antes de eliminar
    db.add(SecurityLog(
        user_id=current_user.id,
        event_type="admin_user_deleted",
        description=f"Admin {current_user.username} elimino usuario {username} (ID: {user_id})",
        ip_address=None,
        user_agent="superadmin-panel",
    ))
    db.commit()

    # Eliminar usuario (cascade elimina sessions, clients, products, sales, payment_intents)
    db.delete(user)
    db.commit()

    return {"ok": True, "deleted_user": username}


@router.post("/users/{user_id}/mark-referral-paid")
def admin_mark_referral_paid(
    user_id: int,
    current_user: Main = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_superadmin(current_user)

    user = db.query(Main).filter(Main.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")

    rows = db.query(PaymentIntent).filter(
        PaymentIntent.referral_user_id == user_id,
        PaymentIntent.status.in_(["paid", "consumed"]),
        PaymentIntent.purpose == "membership",
        PaymentIntent.referral_commission_amount > 0,
        or_(
            PaymentIntent.referral_commission_paid.is_(False),
            PaymentIntent.referral_commission_paid.is_(None),
        ),
    ).all()

    if not rows:
        return {"ok": True, "updated": 0, "amount": 0.0}

    now = datetime.now(timezone.utc)
    total_amount = 0.0
    for row in rows:
        row.referral_commission_paid = True
        row.referral_commission_paid_at = now
        total_amount += float(row.referral_commission_amount or 0.0)

    db.add(SecurityLog(
        user_id=current_user.id,
        event_type="admin_referral_payout_marked",
        description=(
            f"Admin {current_user.username} marco comisiones de referido como pagadas "
            f"para {user.username} por ${total_amount:.2f}"
        ),
        ip_address=None,
        user_agent="superadmin-panel",
    ))
    db.commit()

    return {"ok": True, "updated": len(rows), "amount": round(total_amount, 2)}


@router.get("/payments")
def admin_payments(
    q: str = "",
    status: str = "",
    page: int = 1,
    page_size: int = 20,
    current_user: Main = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_superadmin(current_user)

    safe_page, safe_size, offset = _paginate(page, page_size)
    query = db.query(PaymentIntent)
    query = query.filter(PaymentIntent.purpose == "membership")

    q_text = _normalize_text(q)
    if q_text:
        clauses = [
            PaymentIntent.full_name.ilike(f"%{q_text}%"),
            PaymentIntent.contact.ilike(f"%{q_text}%"),
            PaymentIntent.ally_id.ilike(f"%{q_text}%"),
            PaymentIntent.payment_token.ilike(f"%{q_text}%"),
        ]
        if q_text.isdigit():
            clauses.append(PaymentIntent.id == int(q_text))
        query = query.filter(or_(*clauses))

    status_text = _normalize_text(status)
    if status_text:
        query = query.filter(PaymentIntent.status == status_text)

    total = query.count()
    intents = query.order_by(PaymentIntent.created_at.desc()).offset(offset).limit(safe_size).all()

    user_ids = set()
    for intent in intents:
        if intent.user_id:
            user_ids.add(intent.user_id)
        if intent.referral_user_id:
            user_ids.add(intent.referral_user_id)

    users_map = {}
    if user_ids:
        users = db.query(Main).filter(Main.id.in_(list(user_ids))).all()
        users_map = {user.id: user.username for user in users}

    return {
        "items": [
            {
                "id": intent.id,
                "payment_token": intent.payment_token,
                "status": intent.status,
                "plan_code": intent.plan_code,
                "plan_label": intent.plan_label,
                "base_amount": float(intent.base_amount),
                "exact_amount": float(intent.exact_amount),
                "full_name": intent.full_name,
                "contact": intent.contact,
                "ally_id": intent.ally_id,
                "user_id": intent.user_id,
                "user_username": users_map.get(intent.user_id),
                "referral_user_id": intent.referral_user_id,
                "referral_username": users_map.get(intent.referral_user_id),
                "referral_commission_amount": float(intent.referral_commission_amount or 0.0),
                "referral_commission_paid": bool(getattr(intent, "referral_commission_paid", False)),
                "referral_commission_paid_at": intent.referral_commission_paid_at,
                "created_at": intent.created_at,
                "paid_at": intent.paid_at,
                "expires_at": intent.expires_at,
                "consumed_at": intent.consumed_at,
            }
            for intent in intents
        ],
        "meta": {
            "page": safe_page,
            "page_size": safe_size,
            "total": total,
            "total_pages": max(1, (total + safe_size - 1) // safe_size),
        },
    }


@router.get("/store-orders")
def admin_store_orders(
    q: str = "",
    payout_status: str = "",
    order_status: str = "",
    page: int = 1,
    page_size: int = 20,
    current_user: Main = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_superadmin(current_user)

    safe_page, safe_size, offset = _paginate(page, page_size)
    query = db.query(StoreOrder, Main.username.label("owner_username"), Product.nombre.label("product_name")).join(
        Main,
        Main.id == StoreOrder.owner_user_id,
    ).join(
        Product,
        Product.id == StoreOrder.product_id,
    )

    q_text = _normalize_text(q)
    if q_text:
        query = query.filter(or_(
            Main.username.ilike(f"%{q_text}%"),
            Product.nombre.ilike(f"%{q_text}%"),
            StoreOrder.customer_name.ilike(f"%{q_text}%"),
            StoreOrder.customer_contact.ilike(f"%{q_text}%"),
            cast(StoreOrder.id, String).ilike(f"%{q_text}%"),
        ))

    payout_status_text = _normalize_text(payout_status)
    if payout_status_text:
        query = query.filter(StoreOrder.payout_status == payout_status_text)

    order_status_text = _normalize_text(order_status)
    if order_status_text:
        query = query.filter(StoreOrder.status == order_status_text)

    total = query.count()
    rows = query.order_by(StoreOrder.created_at.desc()).offset(offset).limit(safe_size).all()

    return {
        "items": [
            {
                "id": order.id,
                "owner_user_id": order.owner_user_id,
                "owner_username": owner_username,
                "product_name": product_name,
                "quantity": order.quantity,
                "total_amount": float(order.total_amount or 0.0),
                "customer_name": order.customer_name,
                "customer_contact": order.customer_contact,
                "order_status": order.status,
                "payout_status": order.payout_status,
                "created_at": order.created_at,
                "paid_at": order.paid_at,
                "payout_paid_at": order.payout_paid_at,
            }
            for order, owner_username, product_name in rows
        ],
        "meta": {
            "page": safe_page,
            "page_size": safe_size,
            "total": total,
            "total_pages": max(1, (total + safe_size - 1) // safe_size),
        },
    }


@router.post("/store-orders/{order_id}/mark-payout")
async def admin_mark_store_order_payout(
    order_id: int,
    payload: AdminStorePayoutUpdate,
    current_user: Main = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_superadmin(current_user)

    order = db.query(StoreOrder).filter(StoreOrder.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Pedido no encontrado")

    owner = db.query(Main).filter(Main.id == order.owner_user_id).first()
    if not owner:
        raise HTTPException(status_code=404, detail="Dueño de tienda no encontrado")

    order.payout_status = payload.payout_status
    order.payout_paid_at = datetime.now(timezone.utc) if payload.payout_status == "paid" else None

    db.add(SecurityLog(
        user_id=current_user.id,
        event_type="admin_store_payout_marked",
        description=(
            f"Admin {current_user.username} marco liquidacion {payload.payout_status} "
            f"para pedido tienda #{order.id} del usuario {owner.username}"
        ),
        ip_address=None,
        user_agent="superadmin-panel",
    ))
    db.commit()

    await _notify_user_action(
        owner,
        (
            f"La liquidacion de tu pedido de tienda #{order.id} fue marcada como "
            f"{'pagada' if payload.payout_status == 'paid' else 'pendiente'} por superadmin."
        ),
    )

    return {
        "ok": True,
        "order_id": order.id,
        "payout_status": order.payout_status,
        "payout_paid_at": order.payout_paid_at,
    }


@router.delete("/payments/{payment_id}")
async def admin_delete_payment(
    payment_id: int,
    current_user: Main = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_superadmin(current_user)

    payment = db.query(PaymentIntent).filter(PaymentIntent.id == payment_id).first()
    if not payment:
        raise HTTPException(status_code=404, detail="Pago no encontrado")

    user = db.query(Main).filter(Main.id == payment.user_id).first() if payment.user_id else None

    db.add(SecurityLog(
        user_id=current_user.id,
        event_type="admin_delete_payment",
        description=f"Admin {current_user.username} elimino pago id={payment.id}",
        ip_address=None,
        user_agent="superadmin-panel",
    ))
    db.delete(payment)
    db.commit()

    if user:
        await _notify_user_action(user, f"Un pago asociado a tu cuenta fue eliminado por superadmin (id {payment_id}).")

    return {"ok": True}


@router.post("/membership/scan-expirations")
async def admin_scan_membership_expirations(
    current_user: Main = Depends(get_current_user),
    db: Session = Depends(get_db),
    x_poller_token: str = Header(default="", alias="X-Poller-Token"),
):
    # Permite ejecución por superadmin logueado o por token para cron.
    is_token_mode = bool(x_poller_token)
    if is_token_mode:
        from backend.core.config import settings
        if not settings.spin_mail_poller_token or x_poller_token != settings.spin_mail_poller_token:
            raise HTTPException(status_code=401, detail="Token de polling invalido")
    else:
        _require_superadmin(current_user)

    now = datetime.now(timezone.utc)
    tomorrow = now + timedelta(days=1)

    candidates = db.query(Main).filter(
        Main.membership_expires_at.isnot(None),
        Main.membership_level != "admin",
    ).all()

    warned = 0
    expired = 0

    for user in candidates:
        expires_at = user.membership_expires_at
        if not expires_at:
            continue

        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)

        # Aviso de próximo vencimiento (24h)
        if now <= expires_at <= tomorrow and user.active:
            already_warned = db.query(SecurityLog).filter(
                SecurityLog.event_type == "membership_expiry_warning",
                SecurityLog.description.contains(f"user_id={user.id}"),
                func.date(SecurityLog.timestamp) == now.date(),
            ).first()
            if not already_warned:
                await _notify_user_action(
                    user,
                    f"Tu membresia vence el {expires_at.strftime('%Y-%m-%d %H:%M:%S')}. Realiza tu pago para evitar suspension.",
                )
                db.add(SecurityLog(
                    user_id=user.id,
                    event_type="membership_expiry_warning",
                    description=f"Aviso de vencimiento enviado user_id={user.id}",
                    ip_address=None,
                    user_agent="membership-scanner",
                ))
                warned += 1

        # Vencida -> desactivar y notificar
        if expires_at < now and user.active:
            user.active = False
            db.add(SecurityLog(
                user_id=user.id,
                event_type="membership_expired",
                description=f"Membresia vencida, cuenta desactivada user_id={user.id}",
                ip_address=None,
                user_agent="membership-scanner",
            ))
            await _notify_user_action(
                user,
                "Tu membresia vencio y tu cuenta fue desactivada. Realiza tu pago para reactivar acceso.",
            )
            expired += 1

    db.commit()

    return {
        "ok": True,
        "warned": warned,
        "expired_deactivated": expired,
    }


@router.post("/users/create-membership")
async def admin_create_membership_user(
    payload: AdminMembershipCreate,
    request: Request,
    current_user: Main = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_superadmin(current_user)

    username = _normalize_text(payload.username)
    membership_level = _normalize_text(payload.membership_level).lower() or "mensual"
    ally_id = _normalize_text(payload.ally_id) or None
    requested_store_slug = _normalize_store_slug(payload.store_slug)
    store_title = _normalize_text(payload.store_title) or None
    store_description = _normalize_text(payload.store_description) or None
    store_contact_email = _normalize_text(payload.store_contact_email) or None
    store_app_password = _normalize_text(payload.store_app_password) or None
    store_enabled = True if membership_level == "suprema" else bool(payload.store_enabled)

    if requested_store_slug and db.query(Main).filter(Main.store_slug == requested_store_slug).first():
        raise HTTPException(status_code=400, detail="Slug de tienda ya existe")

    if store_enabled:
        if requested_store_slug:
            store_slug = requested_store_slug
        else:
            base_slug = _normalize_store_slug(username) or "tienda"
            store_slug = _generate_unique_store_slug(db, base_slug)
    else:
        store_slug = requested_store_slug

    if db.query(Main).filter(Main.username == username).first():
        raise HTTPException(status_code=400, detail="Username ya existe")

    if payload.tlg_id and db.query(Main).filter(Main.tlg_id == payload.tlg_id).first():
        raise HTTPException(status_code=400, detail="Telegram ID ya registrado")

    if store_enabled and membership_level != "suprema":
        raise HTTPException(status_code=400, detail="Solo plan suprema puede iniciar con tienda activa")

    if store_enabled and not store_slug:
        raise HTTPException(status_code=400, detail="Debes definir slug para activar tienda")

    membership_expires_at = _resolve_membership_expiration(
        membership_level,
        payload.membership_expires_at,
        payload.duration_days,
    )

    new_user = Main(
        username=username,
        password_hash=get_password_hash(payload.password),
        tlg_id=payload.tlg_id,
        telegram_chat_id=_normalize_text(payload.telegram_chat_id) or None,
        membership_level=membership_level,
        membership_expires_at=membership_expires_at,
        ally_id=ally_id,
        active=payload.active,
        banned=payload.banned,
        is_super_admin=False,
        store_enabled=store_enabled,
        store_slug=store_slug,
        store_title=store_title,
        store_description=store_description,
        store_contact_email=store_contact_email,
        store_app_password=store_app_password,
    )

    db.add(new_user)
    db.flush()

    db.add(SecurityLog(
        user_id=current_user.id,
        event_type="admin_create_membership_user",
        description=f"Admin {current_user.username} creo usuario {new_user.username} con plan {membership_level}",
        ip_address=None,
        user_agent="superadmin-panel",
    ))

    db.commit()
    db.refresh(new_user)

    base_url = (settings.app_url or "").strip() or str(request.base_url).rstrip('/')
    base_url = base_url.rstrip('/')
    login_url = f"{base_url}/login"
    await _notify_user_action(
        new_user,
        (
            f"Tu cuenta fue creada por superadmin con plan {membership_level}.\n\n"
            f"Como ingresar:\n"
            f"- Usuario: `{new_user.username}`\n"
            f"- Contraseña: `{payload.password}`\n"
            f"- Acceso: {login_url}"
        ),
    )

    return {
        "ok": True,
        "user": {
            "id": new_user.id,
            "username": new_user.username,
            "membership_level": new_user.membership_level,
            "membership_expires_at": new_user.membership_expires_at,
            "active": new_user.active,
            "banned": new_user.banned,
            "store_enabled": new_user.store_enabled,
            "store_slug": new_user.store_slug,
        },
    }


@router.post("/notifications/send")
async def admin_send_notification(
    payload: AdminNotificationSend,
    current_user: Main = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _require_superadmin(current_user)

    target_type = payload.target_type
    query = db.query(Main)

    if target_type == "single":
        if not payload.user_id:
            raise HTTPException(status_code=400, detail="user_id es requerido para target_type=single")
        query = query.filter(Main.id == payload.user_id)
    elif target_type == "active":
        query = query.filter(Main.active.is_(True), Main.banned.is_(False))
    elif target_type == "inactive":
        query = query.filter(Main.active.is_(False))
    elif target_type == "expiring_24h":
        now = datetime.now(timezone.utc)
        tomorrow = now + timedelta(days=1)
        query = query.filter(
            Main.membership_expires_at.isnot(None),
            Main.membership_level != "admin",
            Main.membership_expires_at >= now,
            Main.membership_expires_at <= tomorrow,
        )

    users = query.order_by(Main.id.asc()).all()
    message = _normalize_text(payload.message)

    sent = 0
    skipped_no_chat = 0

    for user in users:
        chat_id = user.telegram_chat_id or user.tlg_id
        if not chat_id:
            skipped_no_chat += 1
            continue

        await telegram_service.send_text_message(
            str(chat_id),
            f"📢 *Mensaje del Superadmin*\n\n{message}",
        )
        sent += 1

    db.add(SecurityLog(
        user_id=current_user.id,
        event_type="admin_notification_sent",
        description=f"Admin {current_user.username} envio notificacion target={target_type} enviados={sent} omitidos={skipped_no_chat}",
        ip_address=None,
        user_agent="superadmin-panel",
    ))
    db.commit()

    return {
        "ok": True,
        "target_type": target_type,
        "total_target_users": len(users),
        "sent": sent,
        "skipped_no_chat": skipped_no_chat,
    }


@router.get("/security-logs", response_model=SecurityLogsPageResponse)
def get_security_logs(
    page: int = 1,
    page_size: int = 20,
    event_type: Optional[str] = None,
    user_id: Optional[int] = None,
    current_user: Main = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Obtiene logs de seguridad con paginación"""
    _require_superadmin(current_user)

    # Validar paginación
    page = max(1, page)
    page_size = min(max(1, page_size), 100)  # Max 100 items por página
    offset = (page - 1) * page_size

    # Construir query
    query = db.query(SecurityLog)

    if event_type:
        query = query.filter(SecurityLog.event_type == event_type)

    if user_id:
        query = query.filter(SecurityLog.user_id == user_id)

    # Contar total antes de paginar
    total = query.count()

    # Paginar y ordenar por más reciente
    logs = query.order_by(SecurityLog.timestamp.desc()).offset(offset).limit(page_size).all()

    # Convertir a response model
    items = [
        SecurityLogResponse(
            id=log.id,
            user_id=log.user_id,
            event_type=log.event_type,
            description=log.description,
            ip_address=log.ip_address,
            user_agent=log.user_agent,
            timestamp=log.timestamp,
        )
        for log in logs
    ]

    total_pages = (total + page_size - 1) // page_size

    return SecurityLogsPageResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )
