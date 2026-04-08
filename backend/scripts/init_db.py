#!/usr/bin/env python
"""
Script para probar la conexión con la base de datos y crear tablas.
"""
import sys
import os

# Agregar el padre del directorio backend al path
project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, project_root)

from backend.core.database import engine, Base
from backend.models import Main, Client, Product, Sale

try:
    print("Creando tablas...")
    Base.metadata.create_all(bind=engine)
    print("✅ Tablas creadas correctamente")
except Exception as e:
    print(f"❌ Error al crear tablas: {e}")
    import traceback
    traceback.print_exc()
