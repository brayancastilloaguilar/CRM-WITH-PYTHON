from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from typing import List
from ....core.database import get_db
from ....models import SecurityLog
from ....schemas import SecurityLog as SecurityLogSchema
from ....core.auth import get_current_user
from ....models import Main

router = APIRouter()

@router.get("/logs", response_model=List[SecurityLogSchema])
def get_security_logs(
    db: Session = Depends(get_db),
    current_user: Main = Depends(get_current_user)
):
    """
    Obtener logs de seguridad del usuario actual.
    """
    logs = db.query(SecurityLog).filter(
        SecurityLog.user_id == current_user.id
    ).order_by(SecurityLog.timestamp.desc()).limit(50).all()

    return logs