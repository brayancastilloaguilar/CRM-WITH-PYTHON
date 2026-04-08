import os
import asyncio
from datetime import datetime
from typing import Optional
import json
import urllib.request


class TelegramService:
    def __init__(self):
        self.api_id = os.getenv("TELEGRAM_API_ID")
        self.api_hash = os.getenv("TELEGRAM_API_HASH")
        self.bot_token = os.getenv("TELEGRAM_BOT_TOKEN")
        self.base_url: Optional[str] = None
        self.bot_username_cache: Optional[str] = None

    async def initialize(self):
        """Inicializar configuracion de Telegram"""
        if not self.bot_token:
            print("Warning: Telegram credentials not configured")
            return

        self.base_url = f"https://api.telegram.org/bot{self.bot_token}"
        print("Telegram bot initialized")

    async def send_login_notification(
        self,
        chat_id: str,
        username: str,
        ip_address: str,
        user_agent: str = "",
        session_id: str = "",
        fingerprint: str = "",
        session_created_at: Optional[datetime] = None,
        session_expires_at: Optional[datetime] = None,
        revoke_url: Optional[str] = None,
        is_unusual_ip: bool = False,
    ):
        """Enviar notificacion de login con datos de sesion.
        El boton para cerrar la sesion se adjunta siempre que exista revoke_url.
        """
        if not self.base_url:
            return

        now = session_created_at or datetime.now()
        expires = session_expires_at

        try:
            ip_flag = "\u26a0\ufe0f *IP no reconocida*\n" if is_unusual_ip else ""
            message = (
                "\U0001f6a8 *Nuevo Inicio de Sesion*\n\n"
                + ip_flag
                + f"\U0001f464 *Usuario:* `{username}`\n"
                f"\U0001f310 *IP:* `{ip_address}`\n"
                f"\u23f0 *Hora:* `{now.strftime('%Y-%m-%d %H:%M:%S')}`\n"
                + (f"\u231b *Expira:* `{expires.strftime('%Y-%m-%d %H:%M:%S')}`\n" if expires else "")
                + (f"\U0001f5a5\ufe0f *User-Agent:* `{user_agent[:80]}`\n" if user_agent else "")
                + (f"\U0001f511 *Session ID:* `{session_id[:20]}...`\n" if session_id else "")
                + (f"\U0001f512 *Fingerprint:* `{fingerprint[:20]}...`" if fingerprint else "")
            ).strip()

            body = {
                "chat_id": str(chat_id),
                "text": message,
                "parse_mode": "Markdown",
            }

            if revoke_url:
                body["reply_markup"] = {
                    "inline_keyboard": [[
                        {
                            "text": "\U0001f534 Cerrar esta sesion",
                            "url": revoke_url,
                        }
                    ]]
                }

            payload = json.dumps(body).encode("utf-8")
            req = urllib.request.Request(
                f"{self.base_url}/sendMessage",
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )

            def _send_request():
                with urllib.request.urlopen(req, timeout=10) as resp:
                    resp.read()

            await asyncio.to_thread(_send_request)
        except Exception as e:
            print(f"Error sending Telegram message: {e}")

    async def send_text_message(self, chat_id: str, text: str):
        """Enviar mensaje simple en texto plano/Markdown."""
        if not self.base_url:
            return

        try:
            body = {
                "chat_id": str(chat_id),
                "text": text,
                "parse_mode": "Markdown",
            }

            payload = json.dumps(body).encode("utf-8")
            req = urllib.request.Request(
                f"{self.base_url}/sendMessage",
                data=payload,
                headers={"Content-Type": "application/json"},
                method="POST",
            )

            def _send_request():
                with urllib.request.urlopen(req, timeout=10) as resp:
                    resp.read()

            await asyncio.to_thread(_send_request)
        except Exception as e:
            print(f"Error sending Telegram text message: {e}")

    async def stop(self):
        """No-op para compatibilidad"""
        return

    def get_bot_url(self) -> Optional[str]:
        """Obtiene la URL publica del bot para flujos de ayuda en frontend."""
        if not self.bot_token:
            return None

        if self.bot_username_cache:
            return f"https://t.me/{self.bot_username_cache}"

        if not self.base_url:
            self.base_url = f"https://api.telegram.org/bot{self.bot_token}"

        try:
            req = urllib.request.Request(f"{self.base_url}/getMe", method="GET")
            with urllib.request.urlopen(req, timeout=10) as resp:
                payload = json.loads(resp.read().decode("utf-8", errors="ignore"))

            if payload.get("ok") and payload.get("result", {}).get("username"):
                self.bot_username_cache = payload["result"]["username"]
                return f"https://t.me/{self.bot_username_cache}"
        except Exception as e:
            print(f"Error fetching Telegram bot url: {e}")

        return None


# Instancia global
telegram_service = TelegramService()
