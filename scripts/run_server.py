#!/usr/bin/env python3
"""
Script para ejecutar el servidor FastAPI en modo desarrollo.
"""

import uvicorn
import os
from pathlib import Path

def main():
    """Ejecuta el servidor FastAPI"""
    # Cambiar al directorio del proyecto
    project_root = Path(__file__).parent.parent
    os.chdir(project_root)

    print("🚀 Iniciando servidor HKRELHR...")
    print("📍 URL: http://localhost:8000")
    print("📚 Docs: http://localhost:8000/docs")
    print("🔄 Recarga automática activada")
    print("=" * 50)

    uvicorn.run(
        "backend.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        reload_dirs=["backend"],
        log_level="info"
    )

if __name__ == "__main__":
    main()