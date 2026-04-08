#!/usr/bin/env python3
import os
from datetime import datetime, timedelta, timezone

os.environ['DATABASE_URL'] = 'sqlite:///./orm_database.db'
os.environ['SECRET_KEY'] = 'test-secret'
os.environ['ALGORITHM'] = 'HS256'

from backend.core.database import SessionLocal
from backend.models import Main

db = SessionLocal()

# Get admin user
admin = db.query(Main).filter(Main.username == "admin").first()
if admin:
    # Make membership expire yesterday
    admin.membership_expires_at = datetime.now(timezone.utc) - timedelta(days=1)
    db.commit()
    print(f"✅ Usuario admin actualizado: membresía vencida el {admin.membership_expires_at}")
else:
    print("❌ Usuario admin no existe")

db.close()
