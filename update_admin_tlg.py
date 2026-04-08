#!/usr/bin/env python
"""Script para agregar Telegram ID al usuario admin"""

import sys
sys.path.insert(0, 'c:\\Users\\PC\\Desktop\\ORM')

from backend.core.database import SessionLocal
from backend.models import Main

def update_admin_telegram_id():
    db = SessionLocal()
    try:
        # Buscar usuario admin
        admin = db.query(Main).filter(Main.username == "admin").first()
        
        if not admin:
            print("❌ Usuario 'admin' no encontrado")
            return False
        
        # Actualizar Telegram ID
        admin.tlg_id = 7707537768
        db.commit()
        db.refresh(admin)
        
        print(f"✅ Telegram ID actualizado exitosamente")
        print(f"   Usuario: {admin.username}")
        print(f"   Telegram ID: {admin.tlg_id}")
        return True
        
    except Exception as e:
        print(f"❌ Error: {e}")
        db.rollback()
        return False
    finally:
        db.close()

if __name__ == "__main__":
    update_admin_telegram_id()
