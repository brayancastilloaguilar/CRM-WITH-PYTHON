#!/usr/bin/env python
"""
Script para crear un usuario super admin del sistema.
Uso: python create_super_admin.py
"""
import sys
import os

# Ensure the project root is on sys.path so imports work
script_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.abspath(os.path.join(script_dir, "..", ".."))
sys.path.insert(0, project_root)

from backend.core.database import SessionLocal
from backend.models import Main
from backend.core.auth import get_password_hash

def create_super_admin():
    db = SessionLocal()
    
    try:
        # Verificar si ya existe un super admin
        existing_admin = db.query(Main).filter(Main.is_super_admin == True).first()
        if existing_admin:
            print(f"Ya existe un super admin: {existing_admin.username}")
            return
        
        # Crear el super admin
        username = "superadmin"
        password = "SuperAdmin2024!"
        
        # Verificar que el usuario no existe
        existing_user = db.query(Main).filter(Main.username == username).first()
        if existing_user:
            print(f"El usuario '{username}' ya existe. Por favor elige otro nombre.")
            return
        
        # Crear el nuevo usuario super admin
        super_admin = Main(
            username=username,
            password_hash=get_password_hash(password),
            is_super_admin=True,
            active=True,
            membership_level="admin"
        )
        
        db.add(super_admin)
        db.commit()
        
        print("Super admin creado exitosamente!")
        print(f"Credenciales:")
        print(f"   Usuario: {username}")
        print(f"   Contraseña: {password}")
        print("\nIMPORTANTE: Cambia la contraseña después del primer login")
        print("Este usuario puede ver y manipular todos los registros del sistema")
    
    except Exception as e:
        print(f"Error al crear super admin: {e}")
        db.rollback()
    finally:
        db.close()

if __name__ == "__main__":
    create_super_admin()
