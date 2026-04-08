#!/usr/bin/env python3
"""
Script para inicializar la base de datos con las tablas necesarias.
Ejecutar después de configurar la conexión a PostgreSQL.
"""

import sys
import os
from pathlib import Path

# Agregar el directorio raíz al path de Python
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from backend.core.database import Base, engine
from backend import models  # Importar modelos para registrar tablas nuevas

def init_database():
    """Crea todas las tablas en la base de datos"""
    try:
        print("Creando tablas en la base de datos...")
        Base.metadata.create_all(bind=engine)
        print("✅ Tablas creadas exitosamente!")
        print("\nTablas creadas:")
        print("- main (usuarios)")
        print("- sessions (sesiones de usuario)")
        print("- clients (clientes)")
    except Exception as e:
        print(f"❌ Error al crear las tablas: {e}")
        return False
    return True

if __name__ == "__main__":
    init_database()