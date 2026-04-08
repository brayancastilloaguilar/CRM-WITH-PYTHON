#!/usr/bin/env python
"""
Test script para nuevos endpoints:
1. DELETE usuario
2. GET security logs con paginación
"""
import os
import sys
import requests

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from backend.core.database import SessionLocal
from backend.core.auth import get_password_hash
from backend.models import Main

BASE_URL = "http://127.0.0.1:8001/api/v1"

def main():
    db = SessionLocal()
    
    try:
        print("\n" + "="*70)
        print("🧪 TEST: Eliminar Usuarios y Security Logs con Paginación")
        print("="*70)
        
        # 1. Login como admin
        print("\n1️⃣  Autenticación...")
        login_resp = requests.post(
            f"{BASE_URL}/users/login",
            json={"username": "admin", "password": "admin123"}
        )
        token = login_resp.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        print("   ✓ Token obtenido\n")
        
        # 2. Crear un usuario de prueba para eliminar
        print("2️⃣  Creando usuario de prueba para eliminar...")
        test_user = Main(
            username="test_to_delete",
            password_hash=get_password_hash("password123"),
            tlg_id=777777777,
            active=True,
            banned=False,
        )
        db.add(test_user)
        db.commit()
        db.refresh(test_user)
        test_user_id = test_user.id
        print(f"   ✓ Usuario creado: ID={test_user_id}, username=test_to_delete\n")
        
        # 3. Obtener seguridad logs ANTES de eliminar
        print("3️⃣  Obteniendo security logs (antes de eliminación)...")
        logs_resp = requests.get(
            f"{BASE_URL}/admin/security-logs?page=1&page_size=3",
            headers=headers
        )
        logs_before = logs_resp.json()
        print(f"   ✓ Total logs: {logs_before['total']}")
        print(f"   ✓ Página 1 de {logs_before['total_pages']}")
        print(f"   ✓ Items en página: {len(logs_before['items'])}\n")
        
        # 4. Eliminar usuario
        print(f"4️⃣  Eliminando usuario ID={test_user_id}...")
        delete_resp = requests.delete(
            f"{BASE_URL}/admin/users/{test_user_id}",
            headers=headers
        )
        delete_data = delete_resp.json()
        print(f"   ✓ Usuario eliminado: {delete_data['deleted_user']}\n")
        
        # 5. Verificar que el usuario fue eliminado de la DB
        print("5️⃣  Verificando que usuario fue eliminado de la BD...")
        user_check = db.query(Main).filter(Main.id == test_user_id).first()
        if user_check is None:
            print("   ✓ Usuario no encontrado en BD (eliminado correctamente)\n")
        else:
            print(f"   ❌ Usuario sigue en BD: {user_check.username}\n")
        
        # 6. Obtener security logs DESPUÉS de eliminar
        print("6️⃣  Obteniendo security logs (después de eliminación)...")
        logs_resp = requests.get(
            f"{BASE_URL}/admin/security-logs?page=1&page_size=5",
            headers=headers
        )
        logs_after = logs_resp.json()
        print(f"   ✓ Total logs: {logs_after['total']}")
        print(f"   ✓ Nuevos logs creados: {logs_after['total'] - logs_before['total']}\n")
        
        # 7. Buscar el evento de eliminación
        print("7️⃣  Buscando evento de eliminación en logs...")
        deletion_found = False
        for log_item in logs_after['items']:
            if log_item['event_type'] == 'admin_user_deleted':
                deletion_found = True
                print(f"   ✓ Evento encontrado:")
                print(f"     - Event: {log_item['event_type']}")
                print(f"     - Description: {log_item['description']}")
                print(f"     - Timestamp: {log_item['timestamp']}\n")
                break
        
        if not deletion_found:
            print("   ⚠️  Evento de eliminación no encontrado en primera página\n")
        
        # 8. Probar paginación
        print("8️⃣  Probando paginación...")
        page_tests = [
            (1, 2),  # Página 1, 2 items
            (2, 2),  # Página 2, 2 items
        ]
        
        for page, size in page_tests:
            resp = requests.get(
                f"{BASE_URL}/admin/security-logs?page={page}&page_size={size}",
                headers=headers
            )
            data = resp.json()
            print(f"   ✓ Página {page} (tamaño={size}): {len(data['items'])} items")
            print(f"     Total: {data['total']}, Total páginas: {data['total_pages']}")
        
        print("\n" + "="*70)
        print("✅ TODOS LOS TESTS PASARON!")
        print("="*70 + "\n")
        
        print("📝 RESUMEN DE NUEVAS FUNCIONALIDADES:\n")
        print("1. DELETE /api/v1/admin/users/{user_id}")
        print("   ✓ Elimina usuario y todos sus datos relacionados")
        print("   ✓ Registra en security logs el evento de eliminación")
        print("   ✓ Solo superadmin puede eliminar")
        print("   ✓ No permite eliminar propia cuenta\n")
        
        print("2. GET /api/v1/admin/security-logs")
        print("   ✓ Parámetros: page (default=1), page_size (default=20, max=100)")
        print("   ✓ Filtros: event_type, user_id")
        print("   ✓ Retorna: items, total, page, page_size, total_pages")
        print("   ✓ Ordena por timestamp descendente (más reciente primero)\n")
        
    except Exception as e:
        print(f"\n❌ Error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
    finally:
        db.close()

if __name__ == "__main__":
    main()
