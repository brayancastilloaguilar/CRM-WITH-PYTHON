#!/usr/bin/env python3
"""
Script para configurar el webhook de Telegram
Reemplaza la URL temporal de ngrok en esta variable antes de ejecutar
"""

import os
import sys
import requests
from dotenv import load_dotenv

load_dotenv()

# Obtener configuración del .env
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
WEBHOOK_SECRET = os.getenv("TELEGRAM_WEBHOOK_SECRET", "")


def discover_ngrok_url() -> str:
    """Detecta la URL publica HTTPS de ngrok usando su API local."""
    try:
        response = requests.get("http://127.0.0.1:4040/api/tunnels", timeout=5)
        response.raise_for_status()
        data = response.json()
        tunnels = data.get("tunnels", [])

        # Priorizar HTTPS para Telegram webhook
        for tunnel in tunnels:
            public_url = (tunnel.get("public_url") or "").strip()
            if public_url.startswith("https://"):
                return public_url

        # Fallback a cualquier URL si no hay HTTPS
        for tunnel in tunnels:
            public_url = (tunnel.get("public_url") or "").strip()
            if public_url:
                return public_url
    except Exception:
        return ""

    return ""

# URL publica de ngrok: primero autodescubre, luego pide input solo si falla.
NGROK_URL = discover_ngrok_url()
if NGROK_URL:
    print(f"✅ URL detectada de ngrok: {NGROK_URL}")
else:
    NGROK_URL = input("Ingresa la URL pública de ngrok (ej: https://xxxx.ngrok-free.app): ").strip()

if not NGROK_URL:
    print("❌ URL de ngrok no ingresada")
    sys.exit(1)

if not BOT_TOKEN:
    print("❌ TELEGRAM_BOT_TOKEN no está configurado en .env")
    sys.exit(1)

# Construir URL del webhook
WEBHOOK_URL = f"{NGROK_URL}/api/v1/payments/telegram/webhook"

print(f"\n📲 Configurando Telegram Webhook")
print(f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
print(f"Bot Token: {BOT_TOKEN[:20]}...")
print(f"Webhook URL: {WEBHOOK_URL}")
print(f"Secret Token: {WEBHOOK_SECRET or '(no configurado)'}")
print(f"━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n")

# 1. Eliminar webhook anterior
print("🔄 Eliminando webhook anterior...")
try:
    response = requests.post(
        f"https://api.telegram.org/bot{BOT_TOKEN}/deleteWebhook",
        json={"drop_pending_updates": True},
        timeout=10
    )
    result = response.json()
    if result.get("ok"):
        print("✅ Webhook anterior eliminado\n")
    else:
        print(f"⚠️  {result.get('description', 'Error desconocido')}\n")
except Exception as e:
    print(f"❌ Error al eliminar webhook: {e}\n")
    sys.exit(1)

# 2. Configurar nuevo webhook
print("🔗 Configurando nuevo webhook...")
webhook_config = {
    "url": WEBHOOK_URL,
    "allowed_updates": ["message", "callback_query", "inline_query"],
    "drop_pending_updates": True
}

if WEBHOOK_SECRET:
    webhook_config["secret_token"] = WEBHOOK_SECRET

try:
    response = requests.post(
        f"https://api.telegram.org/bot{BOT_TOKEN}/setWebhook",
        json=webhook_config,
        timeout=10
    )
    result = response.json()
    
    if result.get("ok"):
        print("✅ ¡Webhook configurado correctamente!")
        print(f"\n📋 Información del Webhook:")
        webhook_info = result.get("result", {})
        if isinstance(webhook_info, dict):
            print(f"  • URL: {webhook_info.get('url', 'N/A')}")
            print(f"  • Conexión: {webhook_info.get('has_custom_certificate', False)}")
            print(f"  • Max Conexiones: {webhook_info.get('max_allowed_connections', 40)}")
            print(f"  • Eventos Permitidos: {', '.join(webhook_info.get('allowed_updates', []))}")
    else:
        print(f"❌ Error: {result.get('description', 'Error desconocido')}")
        sys.exit(1)
        
except Exception as e:
    print(f"❌ Error al configurar webhook: {e}")
    sys.exit(1)

# 3. Verificar estado del webhook
print("\n🔍 Verificando estado del webhook...")
try:
    response = requests.post(
        f"https://api.telegram.org/bot{BOT_TOKEN}/getWebhookInfo",
        timeout=10
    )
    result = response.json()
    
    if result.get("ok"):
        webhook_info = result.get("result", {})
        print(f"✅ Estado actual:")
        print(f"  • URL: {webhook_info.get('url', 'No configurado')}")
        print(f"  • Actualizaciones Pendientes: {webhook_info.get('pending_update_count', 0)}")
        print(f"  • IPv4: {'Configurado' if webhook_info.get('ip_address') else 'No'}") 
        
except Exception as e:
    print(f"❌ Error al verificar webhook: {e}")

print("\n" + "━" * 50)
print("✅ Configuración completada!")
print("━" * 50)
print("\n📝 Próximos pasos:")
print("  1. Abre el chat del bot: https://t.me/hkrelhr_bot")
print("  2. Envía /start para recibir tu Chat ID")
print("  3. El webhook ahora recibirá eventos en tiempo real")
print(f"\n⚠️  IMPORTANTE: La URL de ngrok es temporal (expira en 2 horas)")
print("   Cuando reinicies ngrok, ejecuta este script nuevamente")
