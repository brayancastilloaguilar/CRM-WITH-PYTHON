#!/usr/bin/env python
"""Script para verificar usuarios en la BD"""

import sys
sys.path.insert(0, 'c:\\Users\\PC\\Desktop\\ORM')

from backend.core.database import SessionLocal
from backend.models import Main

def list_users():
    db = SessionLocal()
    try:
        users = db.query(Main).all()
        
        if not users:
            print("❌ No hay usuarios en la base de datos")
            return
        
        print("✅ Usuarios en la base de datos:")
        print("-" * 60)
        for user in users:
            print(f"ID: {user.id}")
            print(f"  Username: {user.username}")
            print(f"  Active: {user.active}")
            print(f"  Banned: {user.banned}")
            print(f"  Membership: {user.membership_level}")
            print(f"  Created: {user.created_at}")
            print("-" * 60)
        
    except Exception as e:
        print(f"❌ Error: {e}")
    finally:
        db.close()

if __name__ == "__main__":
    list_users()
