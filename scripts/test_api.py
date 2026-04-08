#!/usr/bin/env python3
"""
Script de prueba para verificar que la API funciona correctamente.
Ejecutar después de inicializar la base de datos.
"""

import requests
import json

BASE_URL = "http://localhost:8000/api/v1"

def test_health():
    """Prueba el endpoint de health"""
    try:
        response = requests.get("http://localhost:8000/health")
        if response.status_code == 200:
            print("✅ Health check: OK")
            return True
        else:
            print(f"❌ Health check failed: {response.status_code}")
            return False
    except Exception as e:
        print(f"❌ Health check error: {e}")
        return False

def test_register_user():
    """Prueba el registro de usuario"""
    import time
    user_data = {
        "username": f"testuser{int(time.time())}",  # Username único
        "password": "testpass123",
        "tlg_id": int(time.time() * 1000000),  # Telegram ID único
        "membership_level": "basic",
        "active": True
    }

    try:
        response = requests.post(f"{BASE_URL}/users/register", json=user_data)
        if response.status_code == 200:
            print("✅ User registration: OK")
            return response.json()
        else:
            print(f"❌ User registration failed: {response.status_code} - {response.text}")
            return None
    except Exception as e:
        print(f"❌ User registration error: {e}")
        return None

def test_login():
    """Prueba el login"""
    login_data = {
        "username": "testuser",
        "password": "testpass123"
    }

    try:
        response = requests.post(f"{BASE_URL}/users/login", json=login_data)
        if response.status_code == 200:
            print("✅ User login: OK")
            return response.json()
        else:
            print(f"❌ User login failed: {response.status_code} - {response.text}")
            return None
    except Exception as e:
        print(f"❌ User login error: {e}")
        return None

def test_get_current_user(token):
    """Prueba obtener información del usuario actual"""
    headers = {"Authorization": f"Bearer {token}"}

    try:
        response = requests.get(f"{BASE_URL}/users/me", headers=headers)
        if response.status_code == 200:
            print("✅ Get current user: OK")
            return response.json()
        else:
            print(f"❌ Get current user failed: {response.status_code} - {response.text}")
            return None
    except Exception as e:
        print(f"❌ Get current user error: {e}")
        return None

def run_tests():
    """Ejecuta todas las pruebas"""
    print("🚀 Iniciando pruebas de la API...")
    print("=" * 50)

    # Prueba health
    if not test_health():
        print("❌ Las pruebas fallaron en health check")
        return

    # Registrar usuario
    user = test_register_user()
    if not user:
        print("❌ Las pruebas fallaron en registro")
        return

    # Login
    login_response = test_login()
    if not login_response:
        print("❌ Las pruebas fallaron en login")
        return

    access_token = login_response.get("access_token")
    if not access_token:
        print("❌ No se recibió access token")
        return

    # Obtener usuario actual
    current_user = test_get_current_user(access_token)
    if not current_user:
        print("❌ Las pruebas fallaron al obtener usuario actual")
        return

    print("=" * 50)
    print("🎉 Todas las pruebas pasaron exitosamente!")
    print("\nResumen:")
    print(f"- Usuario registrado: {user.get('username')}")
    print(f"- Token generado: {access_token[:20]}...")
    print(f"- Usuario actual: {current_user.get('username')}")

if __name__ == "__main__":
    run_tests()