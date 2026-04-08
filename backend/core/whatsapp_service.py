"""
Servicio de WhatsApp - Genera enlaces para enviar mensajes
"""
from urllib.parse import urlencode


class WhatsAppService:
    """
    Genera enlaces de WhatsApp para enviar mensajes
    El usuario hace click en el enlace y se abre WhatsApp para enviar
    """

    @staticmethod
    def generate_receipt_link(
        client_phone: str,
        client_name: str,
        product_name: str,
        quantity: int,
        unit_price: float,
        total: float,
        investment: float = None,
        profit: float = None,
        notes: str = None,
    ) -> str:
        """
        Genera un enlace de WhatsApp con el recibo

        Args:
            client_phone: Teléfono del cliente (ej: +34123456789)
            client_name: Nombre del cliente
            product_name: Nombre del producto
            quantity: Cantidad
            unit_price: Precio unitario
            total: Total
            investment: Inversión (opcional)
            profit: Ganancia (opcional)
            notes: Notas (opcional)

        Returns:
            URL de WhatsApp lista para compartir
        """
        # Procesar teléfono
        phone = client_phone.replace(" ", "").replace("-", "").replace("(", "").replace(")", "")
        if not phone.startswith("+"):
            # Si no tiene indicativo, asumir +34 (España)
            phone = f"+34{phone}" if len(phone) <= 9 else f"+{phone}"

        # Construir mensaje del recibo para cliente
        message = f"""*RECIBO DE VENTA* 🧾

    📌 Producto: {product_name}
📦 Cantidad: {quantity}
💵 Precio Unitario: ${unit_price:,.2f}

━━━━━━━━━━━━━━━━━
✅ *TOTAL: ${total:,.2f}*
━━━━━━━━━━━━━━━━━"""

        if notes:
            message += f"\n\n📝 Nota: {notes}"

        # Generar enlace WhatsApp
        params = urlencode({"text": message})
        return f"https://wa.me/{phone.replace('+', '')}?{params}"

    @staticmethod
    def generate_simple_message_link(
        client_phone: str,
        message: str
    ) -> str:
        """
        Genera un enlace simple de WhatsApp

        Args:
            client_phone: Teléfono del cliente
            message: Mensaje a enviar

        Returns:
            URL de WhatsApp
        """
        phone = client_phone.replace(" ", "").replace("-", "").replace("(", "").replace(")", "")
        if not phone.startswith("+"):
            phone = f"+34{phone}" if len(phone) <= 9 else f"+{phone}"

        params = urlencode({"text": message})
        return f"https://wa.me/{phone.replace('+', '')}?{params}"


# Instancia singleton
_whatsapp_service = None


def get_whatsapp_service() -> WhatsAppService:
    """Obtiene la instancia del servicio"""
    global _whatsapp_service
    if _whatsapp_service is None:
        _whatsapp_service = WhatsAppService()
    return _whatsapp_service

