import hashlib
import hmac
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session

from backend.core.database import get_db
from backend.core.config import settings
from backend.core.auth import get_current_user, verify_token
from backend.models import Main, SecurityLog
from backend.models import Session as SessionModel

router = APIRouter()

_REVOKE_SECRET = settings.secret_key.encode()


def make_revoke_token(session_id: str) -> str:
    """Crea un token HMAC para revocar una sesión de forma segura."""
    return hmac.new(_REVOKE_SECRET, session_id.encode(), hashlib.sha256).hexdigest()


def verify_revoke_token(session_id: str, token: str) -> bool:
    expected = make_revoke_token(session_id)
    return hmac.compare_digest(expected, token)


def _payload_from_request(request: Request) -> dict | None:
    auth_header = request.headers.get("authorization", "")
    if not auth_header.lower().startswith("bearer "):
        return None
    return verify_token(auth_header.split(" ", 1)[1])


@router.get("/mine")
def get_my_sessions(
    request: Request,
    db: Session = Depends(get_db),
    current_user: Main = Depends(get_current_user),
):
    payload = _payload_from_request(request) or {}
    current_session_id = payload.get("session_id")

    sessions = db.query(SessionModel).filter(
        SessionModel.user_id == current_user.id,
        SessionModel.is_active == True,
    ).order_by(SessionModel.created_at.desc()).all()

    return [
        {
            "id": session.id,
            "session_id": session.session_id,
            "ip": session.ip,
            "user_agent": session.user_agent,
            "created_at": session.created_at,
            "expires_at": session.expires_at,
            "is_active": session.is_active,
            "is_current": session.session_id == current_session_id,
        }
        for session in sessions
    ]


@router.delete("/{session_id}")
def revoke_my_session(
    session_id: str,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    current_user: Main = Depends(get_current_user),
):
    payload = _payload_from_request(request) or {}
    current_session_id = payload.get("session_id")

    session = db.query(SessionModel).filter(
        SessionModel.session_id == session_id,
        SessionModel.user_id == current_user.id,
        SessionModel.is_active == True,
    ).first()

    if not session:
        raise HTTPException(status_code=404, detail="Sesion no encontrada")

    session.deactivate()
    db.add(SecurityLog(
        user_id=current_user.id,
        event_type="session_revoked",
        description=f"Sesion cerrada manualmente desde dashboard: {session.ip}",
        ip_address=session.ip,
        user_agent=session.user_agent,
        timestamp=datetime.utcnow(),
    ))
    db.commit()

    if session_id == current_session_id:
        response.delete_cookie(key="hkrelhr_access_token", path="/")

    return {"ok": True, "revoked_session_id": session_id, "was_current": session_id == current_session_id}


@router.get("/revoke/{session_id}/{revoke_token}", response_class=HTMLResponse)
def revoke_session(session_id: str, revoke_token: str, db: Session = Depends(get_db)):
    """Revoca una sesión activa mediante un token HMAC firmado. Accionado desde el bot de Telegram."""
    if not verify_revoke_token(session_id, revoke_token):
        return HTMLResponse(content=_page("❌ Token inválido", "El enlace no es válido o ya fue usado."), status_code=403)

    session = db.query(SessionModel).filter(
        SessionModel.session_id == session_id,
        SessionModel.is_active == True,
    ).first()

    if not session:
        return HTMLResponse(content=_page("⚠️ Sesión no encontrada", "La sesión ya fue cerrada o no existe."), status_code=200)

    session.deactivate()
    db.add(SecurityLog(
        user_id=session.user_id,
        event_type="session_revoked",
        description=f"Sesion cerrada desde enlace seguro: {session.ip}",
        ip_address=session.ip,
        user_agent=session.user_agent,
        timestamp=datetime.utcnow(),
    ))
    db.commit()

    return HTMLResponse(content=_page("✅ Sesión cerrada", "La sesión fue revocada correctamente. El dispositivo quedó desconectado."), status_code=200)


def _page(title: str, body: str) -> str:
    return f"""<!doctype html>
<html lang="es">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title}</title>
  <style>
    body {{font-family:system-ui,sans-serif;display:flex;align-items:center;justify-content:center;
           min-height:100vh;margin:0;background:#0f172a;color:#f8fafc}}
    .card {{background:#1e293b;border:1px solid #334155;border-radius:1rem;padding:2rem 2.5rem;
            max-width:380px;text-align:center;box-shadow:0 20px 60px rgba(0,0,0,.5)}}
    h1 {{font-size:1.5rem;margin-bottom:.75rem}}
    p {{color:#94a3b8;margin:0}}
  </style>
</head>
<body>
  <div class="card"><h1>{title}</h1><p>{body}</p></div>
</body>
</html>"""
