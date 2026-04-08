from datetime import datetime, timedelta
from typing import Optional
from fastapi import Depends, HTTPException, status, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy.orm import Session
from backend.core.database import get_db
from backend.core.config import settings
from backend.models import Main, Session as SessionModel
from backend.schemas import User, UserCreate, UserLogin, TokenResponse, RefreshTokenRequest

# Configuración de seguridad
pwd_context = CryptContext(schemes=["sha256_crypt"], deprecated="auto")
security = HTTPBearer()

def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verifica si la contraseña coincide con el hash"""
    return pwd_context.verify(plain_password, hashed_password)

def get_password_hash(password: str) -> str:
    """Genera el hash de una contraseña"""
    return pwd_context.hash(password)

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    """Crea un token de acceso JWT"""
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=settings.access_token_expire_minutes)

    to_encode.update({"exp": expire, "type": "access"})
    encoded_jwt = jwt.encode(to_encode, settings.secret_key, algorithm=settings.algorithm)
    return encoded_jwt

def create_refresh_token(data: dict) -> str:
    """Crea un token de refresco JWT"""
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(days=7)  # Refresh tokens duran 7 días
    to_encode.update({"exp": expire, "type": "refresh"})
    encoded_jwt = jwt.encode(to_encode, settings.secret_key, algorithm=settings.algorithm)
    return encoded_jwt

def verify_token(token: str) -> Optional[dict]:
    """Verifica y decodifica un token JWT"""
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm])
        return payload
    except JWTError:
        return None


def get_valid_session_from_payload(db: Session, payload: dict) -> Optional[SessionModel]:
    """Obtiene la sesión activa asociada a un access token."""
    session_id = payload.get("session_id")
    if not session_id:
        return None

    session = db.query(SessionModel).filter(
        SessionModel.session_id == session_id,
        SessionModel.is_active == True
    ).first()

    if not session:
        return None

    expires_at = session.expires_at
    if expires_at is None:
        return None

    now = datetime.now(expires_at.tzinfo) if getattr(expires_at, "tzinfo", None) else datetime.utcnow()
    if now > expires_at:
        session.is_active = False
        db.commit()
        return None

    return session


def is_membership_expired(user: Main) -> bool:
    """Valida si la membresia del usuario esta vencida."""
    if user.is_super_admin or user.membership_level == "admin":
        return False

    if not user.membership_expires_at:
        return False

    expires_at = user.membership_expires_at
    now = datetime.now(expires_at.tzinfo) if getattr(expires_at, "tzinfo", None) else datetime.utcnow()
    return now > expires_at

def get_current_user(
    request: Request,
    token: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
) -> Main:
    """Obtiene el usuario actual desde el token"""
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    payload = verify_token(token.credentials)
    if payload is None:
        raise credentials_exception

    if payload.get("type") != "access":
        raise credentials_exception

    session = get_valid_session_from_payload(db, payload)
    if session is None:
        raise credentials_exception

    user_id: int = payload.get("sub")
    if user_id is None:
        raise credentials_exception

    user = db.query(Main).filter(Main.id == user_id).first()
    if user is None:
        raise credentials_exception

    if not user.active or user.banned:
        raise HTTPException(status_code=400, detail="User is inactive or banned")

    if is_membership_expired(user):
        allowed_paths = {
            "/api/v1/users/me",
            "/api/v1/users/session-status",
            "/api/v1/users/logout",
        }
        # Superadmin can always use admin endpoints even with expired membership
        is_admin_endpoint = request.url.path.startswith("/api/v1/admin/")
        if is_admin_endpoint and user.is_super_admin:
            pass  # Allow superadmin to use admin endpoints
        elif request.url.path not in allowed_paths:
            raise HTTPException(
                status_code=403,
                detail="Membresia vencida. Debes renovar para seguir usando el sistema.",
            )

    # Actualizar last_activity
    user.last_activity = datetime.utcnow()
    db.commit()

    return user

def authenticate_user(db: Session, username: str, password: str) -> Optional[Main]:
    """Autentica un usuario con username y password"""
    user = db.query(Main).filter(Main.username == username).first()
    if not user:
        return None
    if not verify_password(password, user.password_hash):
        return None
    return user

def create_user_session(db: Session, user: Main, ip: str, user_agent: str) -> SessionModel:
    """Crea una nueva sesión para el usuario"""
    # Desactivar sesiones anteriores del mismo usuario
    db.query(SessionModel).filter(
        SessionModel.user_id == user.id,
        SessionModel.is_active == True
    ).update({"is_active": False})

    # Crear nueva sesión
    session = SessionModel.create_session(
        user_id=user.id,
        tlg_id=user.tlg_id,
        ip=ip,
        user_agent=user_agent
    )

    db.add(session)
    db.commit()
    db.refresh(session)
    return session

def get_active_session(db: Session, session_id: str) -> Optional[SessionModel]:
    """Obtiene una sesión activa por session_id"""
    return get_valid_session_from_payload(db, {"session_id": session_id})

def refresh_user_session(db: Session, refresh_token: str, ip: str, user_agent: str) -> Optional[SessionModel]:
    """Refresca una sesión usando el refresh token"""
    session = db.query(SessionModel).filter(
        SessionModel.refresh_token == refresh_token,
        SessionModel.is_active == True
    ).first()

    if not session:
        return None

    # Verificar fingerprint
    new_fingerprint = SessionModel.generate_fingerprint(user_agent, ip)
    if session.fingerprint != new_fingerprint:
        # Fingerprint cambió, posiblemente sesión comprometida
        session.deactivate()
        db.commit()
        return None

    # Crear nueva sesión
    new_session = SessionModel.create_session(
        user_id=session.user_id,
        tlg_id=session.tlg_id,
        ip=ip,
        user_agent=user_agent
    )

    # Desactivar sesión anterior
    session.deactivate()

    db.add(new_session)
    db.commit()
    db.refresh(new_session)
    return new_session