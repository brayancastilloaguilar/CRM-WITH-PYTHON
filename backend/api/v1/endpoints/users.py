from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status, Request, Response
from sqlalchemy.orm import Session
from sqlalchemy.sql import func
from typing import List, Optional
from backend.core.database import get_db
from backend.core.config import settings
from backend.core.auth import (
    authenticate_user, create_user_session, create_access_token,
    create_refresh_token, get_current_user, refresh_user_session,
    get_password_hash, verify_token, get_valid_session_from_payload, is_membership_expired
)
from backend.core.telegram_service import telegram_service
from backend.core.plan_config import MEMBERSHIP_PLANS
from backend.models import Main, PaymentIntent, SecurityLog, Session as UserSession
from backend.schemas import User, UserCreate, UserLogin, TokenResponse, RefreshTokenRequest, UserUpdate
from backend.api.v1.endpoints.sessions import make_revoke_token

router = APIRouter()

PAYMENT_COOKIE = "hkrelhr_payment_token"

# Transforma MEMBERSHIP_PLANS al formato con días y precio
PAID_PLAN_CONFIG = {
    code: {"membership": code, "days": plan["days"], "price": plan["price"]}
    for code, plan in MEMBERSHIP_PLANS.items()
}


def _normalize_store_slug(value: Optional[str]) -> Optional[str]:
    raw = (value or "").strip().lower()
    if not raw:
        return None
    normalized = "".join(ch if ch.isalnum() or ch == '-' else '-' for ch in raw)
    while '--' in normalized:
        normalized = normalized.replace('--', '-')
    normalized = normalized.strip('-')
    return normalized or None


def _generate_unique_store_slug(db: Session, base_slug: str) -> str:
    candidate = base_slug
    suffix = 2

    while db.query(Main).filter(Main.store_slug == candidate).first():
        candidate = f"{base_slug}-{suffix}"
        suffix += 1

    return candidate


def set_access_cookie(response: Response, access_token: str) -> None:
    response.set_cookie(
        key="hkrelhr_access_token",
        value=access_token,
        httponly=True,
        secure=False,
        samesite="lax",
        max_age=1800,
        path="/",
    )


def set_refresh_cookie(response: Response, refresh_token: str) -> None:
    response.set_cookie(
        key="hkrelhr_refresh_token",
        value=refresh_token,
        httponly=True,
        secure=False,
        samesite="lax",
        max_age=7 * 24 * 60 * 60,
        path="/",
    )

@router.post("/register", response_model=User)
async def register_user(user_data: UserCreate, request: Request, response: Response, db: Session = Depends(get_db)):
    """Registra un nuevo usuario"""
    # Verificar si el username ya existe
    db_user = db.query(Main).filter(Main.username == user_data.username).first()
    if db_user:
        raise HTTPException(status_code=400, detail="Username already registered")

    # Verificar si tlg_id ya existe (tlg_id es OBLIGATORIO)
    if not user_data.tlg_id:
        raise HTTPException(status_code=400, detail="Telegram ID es obligatorio")
    
    db_user_tlg = db.query(Main).filter(Main.tlg_id == user_data.tlg_id).first()
    if db_user_tlg:
        raise HTTPException(status_code=400, detail="Telegram ID already registered")

    payment_token = request.cookies.get(PAYMENT_COOKIE)
    if not payment_token:
        raise HTTPException(status_code=403, detail="Pago no validado. Primero completa tu pago.")

    payment_intent = db.query(PaymentIntent).filter(PaymentIntent.payment_token == payment_token).first()
    if not payment_intent:
        raise HTTPException(status_code=403, detail="Pago no encontrado o cookie invalida")

    if payment_intent.status not in ["paid"]:
        raise HTTPException(status_code=403, detail="El pago aun no esta validado")

    plan_data = PAID_PLAN_CONFIG.get(payment_intent.plan_code)
    if not plan_data:
        raise HTTPException(status_code=400, detail="Plan de pago invalido")

    # Crear usuario
    hashed_password = get_password_hash(user_data.password)
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(days=plan_data["days"])
    auto_store_enabled = plan_data["membership"] == "suprema"
    auto_store_slug = None
    if auto_store_enabled:
        base_slug = _normalize_store_slug(user_data.username) or "tienda"
        auto_store_slug = _generate_unique_store_slug(db, base_slug)

    payload = user_data.model_dump(exclude={"password", "membership_level", "ally_id", "active", "banned", "is_super_admin"})
    db_user = Main(
        **payload,
        membership_level=plan_data["membership"],
        ally_id=payment_intent.ally_id,
        active=True,
        banned=False,
        is_super_admin=False,
        membership_expires_at=expires_at,
        password_hash=hashed_password,
        store_enabled=auto_store_enabled,
        store_slug=auto_store_slug,
        store_title=(user_data.username if auto_store_enabled else None),
    )

    db.add(db_user)
    db.commit()
    db.refresh(db_user)

    payment_intent.user_id = db_user.id
    payment_intent.status = "consumed"
    payment_intent.consumed_at = now
    db.commit()

    # Enviar credenciales de cuenta por Telegram
    try:
        credentials_message = (
            f"✅ *¡Bienvenido a HKRELHR!*\n\n"
            f"Tu cuenta ha sido creada exitosamente.\n\n"
            f"📋 *Credenciales de acceso:*\n"
            f"👤 Usuario: `{user_data.username}`\n"
            f"🔑 Contraseña: `{user_data.password}`\n\n"
            f"📅 Plan: {plan_data['membership']} ({plan_data['days']} días)\n\n"
            f"Accede en:\n"
            f"🌐 http://10.194.18.250:8000/login\n\n"
        
        )
        await telegram_service.send_text_message(
            str(user_data.tlg_id),
            credentials_message
        )
    except Exception as e:
        print(f"⚠️ Error al enviar credenciales por Telegram: {e}")
    
    response.delete_cookie(key=PAYMENT_COOKIE, path="/")
    return db_user

@router.post("/login", response_model=TokenResponse)
async def login_user(user_credentials: UserLogin, request: Request, response: Response, db: Session = Depends(get_db)):
    """Inicia sesión y crea una nueva sesión"""
    user = authenticate_user(db, user_credentials.username, user_credentials.password)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if user.banned:
        raise HTTPException(status_code=400, detail="User is banned")

    if not user.active:
        raise HTTPException(status_code=400, detail="User is inactive")

    # Obtener IP y User-Agent
    client_ip = request.client.host
    user_agent = request.headers.get("user-agent", "")

    # Crear sesión
    session = create_user_session(db, user, client_ip, user_agent)

    # Actualizar último acceso
    user.last_activity = func.now()
    db.commit()

    # Registrar login exitoso
    security_log = SecurityLog(
        user_id=user.id,
        event_type="login",
        description=f"Inicio de sesión exitoso desde {client_ip}",
        ip_address=client_ip,
        user_agent=user_agent
    )
    db.add(security_log)
    db.commit()

    # Enviar notificación de Telegram solo al usuario que inició sesión
    user_chat_id = user.telegram_chat_id or user.tlg_id
    if user_chat_id:
        # Detectar si es una IP inusual (no vista en las últimas 10 sesiones)
        recent_ips = {
            s.ip for s in db.query(UserSession)
            .filter(UserSession.user_id == user.id, UserSession.session_id != session.session_id)
            .order_by(UserSession.created_at.desc())
            .limit(10)
            .all()
        }
        is_unusual_ip = bool(recent_ips) and client_ip not in recent_ips
        base_url = (settings.app_url or "").strip() or str(request.base_url).rstrip("/")
        base_url = base_url.rstrip("/")
        revoke_token = make_revoke_token(session.session_id)
        revoke_url = f"{base_url}/api/v1/sessions/revoke/{session.session_id}/{revoke_token}"

        await telegram_service.send_login_notification(
            str(user_chat_id),
            user.username,
            client_ip,
            user_agent=user_agent,
            session_id=session.session_id,
            fingerprint=session.fingerprint,
            session_created_at=session.created_at,
            session_expires_at=session.expires_at,
            revoke_url=revoke_url,
            is_unusual_ip=is_unusual_ip,
        )

    # Crear tokens
    access_token = create_access_token(data={"sub": str(user.id), "session_id": session.session_id})
    refresh_token = create_refresh_token(data={"sub": str(user.id), "session_id": session.session_id})
    session.refresh_token = refresh_token
    db.commit()
    set_access_cookie(response, access_token)
    set_refresh_cookie(response, refresh_token)

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        user=user,
        expires_in=1800  # 30 minutos
    )

@router.post("/refresh", response_model=TokenResponse)
def refresh_token(refresh_data: RefreshTokenRequest, request: Request, response: Response, db: Session = Depends(get_db)):
    """Refresca los tokens usando el refresh token"""
    payload = verify_token(refresh_data.refresh_token)
    if not payload or payload.get("type") != "refresh":
        raise HTTPException(status_code=401, detail="Invalid refresh token")

    user_id = payload.get("sub")

    user = db.query(Main).filter(Main.id == user_id).first()
    if not user:
        raise HTTPException(status_code=401, detail="User not found")

    # Obtener nueva IP y User-Agent
    client_ip = request.client.host
    user_agent = request.headers.get("user-agent", "")

    # Refrescar sesión
    new_session = refresh_user_session(db, refresh_data.refresh_token, client_ip, user_agent)
    if not new_session:
        raise HTTPException(status_code=401, detail="Session expired or invalid")

    # Crear nuevos tokens
    access_token = create_access_token(data={"sub": str(user.id), "session_id": new_session.session_id})
    refresh_token = create_refresh_token(data={"sub": str(user.id), "session_id": new_session.session_id})
    new_session.refresh_token = refresh_token
    db.commit()
    set_access_cookie(response, access_token)
    set_refresh_cookie(response, refresh_token)

    return TokenResponse(
        access_token=access_token,
        refresh_token=refresh_token,
        user=user,
        expires_in=1800
    )


@router.post("/logout")
def logout_user(request: Request, response: Response, db: Session = Depends(get_db)):
    auth_header = request.headers.get("authorization", "")
    if auth_header.lower().startswith("bearer "):
        payload = verify_token(auth_header.split(" ", 1)[1])
        if payload and payload.get("type") == "access":
            session = get_valid_session_from_payload(db, payload)
            if session:
                session.deactivate()
                db.commit()

    response.delete_cookie(key="hkrelhr_access_token", path="/")
    response.delete_cookie(key="hkrelhr_refresh_token", path="/")
    return {"message": "Sesion cerrada"}


@router.get("/session-status")
def session_status(current_user: Main = Depends(get_current_user)):
    expired = is_membership_expired(current_user)
    return {
        "valid": not expired,
        "user_id": current_user.id,
        "membership_expired": expired,
        "detail": "Membresia vencida. Debes renovar para continuar." if expired else None,
        "payment_url": "/contratar" if expired else None,
    }

@router.get("/me", response_model=User)
def get_current_user_info(current_user: Main = Depends(get_current_user), db: Session = Depends(get_db)):
    """Obtiene la información del usuario actual"""
    last_session = db.query(UserSession).filter(
        UserSession.user_id == current_user.id
    ).order_by(UserSession.created_at.desc()).first()

    return User(
        id=current_user.id,
        tlg_id=current_user.tlg_id,
        username=current_user.username,
        membership_level=current_user.membership_level,
        ally_id=current_user.ally_id,
        active=current_user.active,
        banned=current_user.banned,
        is_super_admin=current_user.is_super_admin,
        telegram_chat_id=current_user.telegram_chat_id,
        last_activity=current_user.last_activity,
        created_at=current_user.created_at,
        last_login_at=last_session.created_at if last_session else None,
        last_login_ip=last_session.ip if last_session else None,
        membership_expires_at=current_user.membership_expires_at,
        store_enabled=current_user.store_enabled,
        store_slug=current_user.store_slug,
        store_title=current_user.store_title,
        store_description=current_user.store_description,
        store_contact_email=current_user.store_contact_email,
        store_suspended_reason=current_user.store_suspended_reason,
    )

@router.get("/", response_model=List[User])
def get_users(skip: int = 0, limit: int = 100, db: Session = Depends(get_db), current_user: Main = Depends(get_current_user)):
    """Obtiene lista de usuarios (solo para usuarios activos)"""
    if current_user.membership_level not in ["admin", "moderator"]:
        raise HTTPException(status_code=403, detail="Not enough permissions")

    users = db.query(Main).offset(skip).limit(limit).all()
    return users

@router.put("/me", response_model=User)
def update_current_user(user_data: UserCreate, db: Session = Depends(get_db), current_user: Main = Depends(get_current_user)):
    """Actualiza la información del usuario actual"""
    update_data = user_data.model_dump(exclude_unset=True, exclude={"password"})

    if "password" in user_data.model_dump():
        update_data["password_hash"] = get_password_hash(user_data.password)

    for field, value in update_data.items():
        setattr(current_user, field, value)

    db.commit()
    db.refresh(current_user)
    return current_user


@router.put("/{user_id}", response_model=User)
def update_user_admin(user_id: int, user_data: UserUpdate, db: Session = Depends(get_db), current_user: Main = Depends(get_current_user)):
    """Actualiza información de cualquier usuario (solo super admins)"""
    if not current_user.is_super_admin:
        raise HTTPException(status_code=403, detail="Solo super admins pueden editar usuarios")

    # Obtener usuario a editar
    target_user = db.query(Main).filter(Main.id == user_id).first()
    if not target_user:
        raise HTTPException(status_code=404, detail="Usuario no encontrado")

    # Actualizar solo los campos que se proporcionaron
    update_data = user_data.model_dump(exclude_unset=True, exclude={"password"})

    # Si se proporciona contraseña, hashearla
    if user_data.password:
        update_data["password_hash"] = get_password_hash(user_data.password)

    for field, value in update_data.items():
        if value is not None:
            setattr(target_user, field, value)

    db.commit()
    db.refresh(target_user)
    return target_user