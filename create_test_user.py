#!/usr/bin/env python3
import os
from datetime import datetime, timezone, timedelta

# Set SQLite database
os.environ['DATABASE_URL'] = 'sqlite:///./orm_database.db'
os.environ['SECRET_KEY'] = 'test-secret'
os.environ['ALGORITHM'] = 'HS256'

from backend.core.database import SessionLocal, Base, engine
from backend.core.auth import get_password_hash
from backend.models import Main

# Crear todas las tablas
Base.metadata.create_all(bind=engine)

db = SessionLocal()

# Verificar si existe usuario admin
admin = db.query(Main).filter(Main.username == "admin").first()
if not admin:
    # Crear usuario admin de prueba
    admin = Main(
        username="admin",
        password_hash=get_password_hash("admin123"),
        active=True,
        banned=False,
        is_super_admin=True,
        membership_level="premium",
        membership_expires_at=datetime.now(timezone.utc) + timedelta(days=365)
    )
    db.add(admin)
    db.commit()
    print("✅ Usuario admin creado: admin / admin123")
else:
    print("✅ Usuario admin ya existe")

# Contar usuarios
users = db.query(Main).count()
print(f"✅ Total usuarios en BD: {users}")

db.close()
