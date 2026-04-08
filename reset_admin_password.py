#!/usr/bin/env python
"""Script para resetear contraseña del usuario admin"""

import sys
sys.path.insert(0, 'c:\\Users\\PC\\Desktop\\ORM')

from backend.core.database import SessionLocal
from backend.models import Main
from backend.core.auth import get_password_hash

def reset_admin_password():
    db = SessionLocal()
    try:
        # Buscar usuario admin
        admin = db.query(Main).filter(Main.username == "admin").first()
        
        if not admin:
            print("❌ Usuario 'admin' no encontrado")
            return False
        
        # Nueva contraseña
        new_password = "admin123"
        admin.password_hash = get_password_hash(new_password)
        
        db.commit()
        db.refresh(admin)
        
        print("✅ Contraseña del admin reseteada exitosamente")
        print(f"   Username: {admin.username}")
        print(f"   Nueva contraseña: {new_password}")
        return True
        
    except Exception as e:
        print(f"❌ Error: {e}")
        db.rollback()
        return False
    finally:
        db.close()

if __name__ == "__main__":
    reset_admin_password()
