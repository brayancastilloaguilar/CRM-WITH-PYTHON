import imaplib
import re
import secrets
from email import message_from_bytes
from email.header import decode_header
from datetime import datetime, timedelta, timezone
from typing import Any, Dict

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.core.auth import get_current_user
from backend.core.config import settings
from backend.core.database import get_db
from backend.core.telegram_service import telegram_service
from backend.core.plan_config import MEMBERSHIP_PLANS
from backend.models import Main, PaymentIntent, StoreOrder, Product, Client, Sale
from backend.schemas import (
    PaymentIntentCreate,
    PaymentIntentResponse,
    PaymentStatusResponse,
    ReferralStatsResponse,
    SpinWebhookPayload,
)

router = APIRouter()

PAYMENT_COOKIE = "hkrelhr_payment_token"
COOKIE_MAX_AGE_SECONDS = 60 * 60
SPIN_TRUSTED_SENDER = "noreply@spinbyoxxo.com.mx"

# Transforma MEMBERSHIP_PLANS al formato esperado por payments.py
PLAN_CONFIG = {
    code: {"label": plan["label"], "amount": plan["price"], "days": plan["days"]}
    for code, plan in MEMBERSHIP_PLANS.items()
}


def _is_valid_chat_id(value: str) -> bool:
    raw = (value or "").strip()
    return bool(re.fullmatch(r"-?[0-9]{6,20}", raw))


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _to_utc_if_needed(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def _build_transfer_concept(payment_token: str) -> str:
    raw_prefix = (settings.transfer_concept_prefix or "HKRELHR").strip().upper()
    safe_prefix = re.sub(r"[^A-Z0-9 ]", "", raw_prefix).strip() or "HKRELHR"
    safe_token = re.sub(r"[^A-Za-z0-9]", "", payment_token or "")
    token_suffix = (safe_token[-6:] if safe_token else "000000").upper()
    return f"{safe_prefix} PAGO {token_suffix}"


def _expire_old_pending(db: Session) -> None:
    now = _utcnow()
    db.query(PaymentIntent).filter(
        PaymentIntent.status == "pending",
        PaymentIntent.expires_at < now,
    ).update({"status": "expired"}, synchronize_session=False)
    db.commit()


def _extract_amount_and_name(email_html: str):
    amount_match = re.search(r"Recibiste\s*\$\s*([0-9]+(?:[\.,][0-9]{1,2})?)", email_html, flags=re.IGNORECASE)
    name_match = re.search(r"Recibiste\s*\$[^d]*de\s*</strong></span><span[^>]*>([^<]+)</span>", email_html, flags=re.IGNORECASE)

    amount = float(amount_match.group(1).replace(',', '.')) if amount_match else None
    payer_name = name_match.group(1).strip() if name_match else None
    return amount, payer_name


def _normalize_sender_email(sender_value: str) -> str:
    raw = (sender_value or "").strip().lower()
    if not raw:
        return ""

    angle_match = re.search(r"<([^>]+)>", raw)
    if angle_match:
        return angle_match.group(1).strip().lower()

    return raw


def _decode_mime_header(value: str) -> str:
    if not value:
        return ""
    parts = decode_header(value)
    decoded = []
    for piece, encoding in parts:
        if isinstance(piece, bytes):
            decoded.append(piece.decode(encoding or "utf-8", errors="ignore"))
        else:
            decoded.append(piece)
    return "".join(decoded)


def _extract_email_html_and_text(raw_message: bytes):
    msg = message_from_bytes(raw_message)
    sender = _decode_mime_header(msg.get("From", ""))
    subject = _decode_mime_header(msg.get("Subject", ""))
    html_body = ""
    text_body = ""

    if msg.is_multipart():
        for part in msg.walk():
            content_type = part.get_content_type()
            content_disposition = str(part.get("Content-Disposition", ""))
            if "attachment" in content_disposition.lower():
                continue

            payload = part.get_payload(decode=True)
            if payload is None:
                continue
            charset = part.get_content_charset() or "utf-8"
            decoded_payload = payload.decode(charset, errors="ignore")

            if content_type == "text/html" and not html_body:
                html_body = decoded_payload
            elif content_type == "text/plain" and not text_body:
                text_body = decoded_payload
    else:
        payload = msg.get_payload(decode=True)
        if payload:
            charset = msg.get_content_charset() or "utf-8"
            content = payload.decode(charset, errors="ignore")
            if msg.get_content_type() == "text/html":
                html_body = content
            else:
                text_body = content

    return sender, subject, html_body or text_body


def _split_name(full_name: str) -> tuple[str, str]:
    parts = [p for p in (full_name or "").strip().split() if p]
    if not parts:
        return "Cliente", "Tienda"
    if len(parts) == 1:
        return parts[0], "Tienda"
    return parts[0], " ".join(parts[1:])


async def _fulfill_store_order_if_needed(intent: PaymentIntent, db: Session) -> None:
    if getattr(intent, "purpose", "membership") != "store_order" or not intent.store_order_id:
        return

    order = db.query(StoreOrder).filter(StoreOrder.id == intent.store_order_id).first()
    if not order:
        return
    if order.status in ["paid", "fulfilled"]:
        return

    owner = db.query(Main).filter(Main.id == order.owner_user_id).first()
    product = db.query(Product).filter(Product.id == order.product_id).first()
    if not owner or not product:
        order.status = "cancelled"
        return

    order.status = "paid"
    order.paid_at = _utcnow()

    contact = (order.customer_contact or "").strip()
    lookup_email = contact if "@" in contact else None
    lookup_phone = contact if contact else None

    client_query = db.query(Client).filter(Client.user_id == owner.id)
    if lookup_email:
        client_query = client_query.filter(Client.email == lookup_email)
    elif lookup_phone:
        client_query = client_query.filter(Client.telefono == lookup_phone)
    else:
        client_query = client_query.filter(Client.id == -1)

    client = client_query.first()
    if not client:
        nombre, apellido = _split_name(order.customer_name)
        synthetic_email = lookup_email or f"storeorder_{order.id}_{owner.id}@store.local"
        client = Client(
            user_id=owner.id,
            nombre=nombre,
            apellido=apellido,
            email=synthetic_email,
            telefono=lookup_phone,
        )
        db.add(client)
        db.flush()

    sale = Sale(
        user_id=owner.id,
        cliente_id=client.id,
        producto_id=product.id,
        producto=product.nombre,
        cantidad=int(order.quantity or 1),
        precio_unitario=float(order.unit_price or 0.0),
        total=float(order.total_amount or 0.0),
        notas=(
            f"Venta desde tienda virtual. Pedido #{order.id}. "
            f"Contacto: {order.customer_contact or '-'}"
        ),
    )
    db.add(sale)

    owner_chat = owner.telegram_chat_id or owner.tlg_id
    if owner_chat:
        await telegram_service.send_text_message(
            str(owner_chat),
            (
                "🛒 *Nuevo pedido pagado en tu tienda*\n\n"
                f"Pedido: `#{order.id}`\n"
                f"Cliente: {order.customer_name}\n"
                f"Contacto: {order.customer_contact}\n"
                f"Producto: {product.nombre}\n"
                f"Cantidad: {order.quantity}\n"
                f"Total: ${float(order.total_amount or 0.0):.2f} MXN\n\n"
                "Entrega el pedido al cliente y registra cualquier nota adicional en tu dashboard."
            ),
        )


async def _process_payment_notification(sender_email: str, email_html: str, db: Session):
    _expire_old_pending(db)

    normalized_sender = _normalize_sender_email(sender_email)
    if normalized_sender != SPIN_TRUSTED_SENDER:
        raise HTTPException(status_code=400, detail="Correo remitente no valido")

    amount, payer_name = _extract_amount_and_name(email_html)
    if amount is None:
        raise HTTPException(status_code=400, detail="No se encontro monto en el correo")

    intent = db.query(PaymentIntent).filter(
        PaymentIntent.status.in_(["pending", "expired"]),
        PaymentIntent.exact_amount == amount,
    ).order_by(PaymentIntent.created_at.asc()).first()

    if not intent:
        raise HTTPException(status_code=404, detail="No existe una intencion pendiente para ese monto")

    intent.status = "paid"
    intent.paid_at = _utcnow()
    intent.referral_commission_amount = round(float(intent.base_amount) * 0.20, 2) if intent.referral_user_id else 0.0
    await _fulfill_store_order_if_needed(intent, db)
    db.commit()

    return {
        "ok": True,
        "matched_intent_id": intent.id,
        "matched_exact_amount": amount,
        "payer_name": payer_name,
        "status": intent.status,
    }


def _sync_recent_spin_emails(db: Session, max_messages: int = 20) -> int:
    """Intenta sincronizar pagos recientes leyendo correos de SPIN."""
    if not settings.spin_mail_imap_host or not settings.spin_mail_username or not settings.spin_mail_password:
        return 0

    matched = 0
    mail = None
    try:
        mail = imaplib.IMAP4_SSL(settings.spin_mail_imap_host, settings.spin_mail_imap_port)
        mail.login(settings.spin_mail_username, settings.spin_mail_password)
        mail.select(settings.spin_mail_folder or "INBOX")

        status, email_ids = mail.search(None, "FROM", SPIN_TRUSTED_SENDER)
        if status != "OK" or not email_ids or not email_ids[0]:
            return 0

        message_ids = email_ids[0].split()[-max_messages:]
        for message_id in message_ids:
            try:
                fetch_status, msg_data = mail.fetch(message_id, "(RFC822)")
                if fetch_status != "OK" or not msg_data or not msg_data[0]:
                    continue

                raw_email = msg_data[0][1]
                sender, _subject, body = _extract_email_html_and_text(raw_email)
                normalized_sender = _normalize_sender_email(sender)
                if normalized_sender != SPIN_TRUSTED_SENDER:
                    continue

                import asyncio
                asyncio.run(_process_payment_notification(normalized_sender, body or "", db))
                matched += 1
            except HTTPException:
                continue
            except Exception:
                continue
    except Exception:
        return matched
    finally:
        if mail is not None:
            try:
                mail.logout()
            except Exception:
                pass

    return matched


@router.post("/create-intent", response_model=PaymentIntentResponse)
def create_payment_intent(payload: PaymentIntentCreate, response: Response, db: Session = Depends(get_db)):
    _expire_old_pending(db)

    plan = PLAN_CONFIG.get(payload.plan_code)
    if not plan:
        raise HTTPException(status_code=400, detail="Plan invalido")

    chat_id = (payload.chat_id or "").strip()
    if not _is_valid_chat_id(chat_id):
        raise HTTPException(status_code=400, detail="Chat ID invalido")

    # Centavos aleatorios para validar de forma exacta por correo bancario.
    cents = (secrets.randbelow(99) + 1) / 100
    exact_amount = round(plan["amount"] + cents, 2)

    referral_user_id = None
    clean_ally_id = (payload.ally_id or "").strip() or None
    if clean_ally_id:
        # Comparación cross-db segura: resolver por string en Python.
        users_with_tlg = db.query(Main).filter(Main.tlg_id.isnot(None)).all()
        referral_user = next((u for u in users_with_tlg if str(u.tlg_id) == clean_ally_id), None)
        referral_user_id = referral_user.id if referral_user else None

    payment_token = secrets.token_urlsafe(24)
    intent = PaymentIntent(
        plan_code=payload.plan_code,
        plan_label=plan["label"],
        base_amount=plan["amount"],
        exact_amount=exact_amount,
        full_name=payload.full_name.strip(),
        contact=payload.contact.strip(),
        business_note=(
            f"{(payload.business_note or '').strip()}\nchat_id:{chat_id}".strip()
            if (payload.business_note or "").strip()
            else f"chat_id:{chat_id}"
        ),
        ally_id=clean_ally_id,
        referral_user_id=referral_user_id,
        payment_token=payment_token,
        status="pending",
        expires_at=_utcnow() + timedelta(hours=1),
    )
    db.add(intent)
    db.commit()
    db.refresh(intent)

    transfer_concept = _build_transfer_concept(intent.payment_token)
    transfer_account_number = (settings.transfer_account_number or "POR_DEFINIR").strip()
    transfer_bank_name = (settings.transfer_bank_name or "").strip() or None
    transfer_account_holder = (settings.transfer_account_holder or "").strip() or None

    response.set_cookie(
        key=PAYMENT_COOKIE,
        value=payment_token,
        httponly=True,
        secure=False,
        samesite="lax",
        max_age=COOKIE_MAX_AGE_SECONDS,
        path="/",
    )

    return PaymentIntentResponse(
        payment_token=payment_token,
        plan_code=intent.plan_code,
        plan_label=intent.plan_label,
        exact_amount=float(intent.exact_amount),
        base_amount=float(intent.base_amount),
        transfer_account_number=transfer_account_number,
        transfer_bank_name=transfer_bank_name,
        transfer_account_holder=transfer_account_holder,
        transfer_concept=transfer_concept,
        transfer_message=(
            f"Transfiere exactamente ${intent.exact_amount:.2f} MXN. "
            "Si transfieres otra cantidad, no se validara automaticamente."
        ),
        status=intent.status,
        expires_at=intent.expires_at,
        ally_id=intent.ally_id,
    )


@router.get("/chat-id-helper")
def get_chat_id_helper():
    bot_url = telegram_service.get_bot_url()
    if not bot_url:
        return {
            "ok": False,
            "bot_url": None,
            "message": "Bot no disponible en este momento.",
        }

    return {
        "ok": True,
        "bot_url": f"{bot_url}?start=get_chat_id",
        "message": "Abre el bot y presiona Start para recibir tu Chat ID.",
    }


@router.post("/telegram/webhook")
async def telegram_chat_id_webhook(
    update: Dict[str, Any],
    x_telegram_bot_api_secret_token: str = Header(default="", alias="X-Telegram-Bot-Api-Secret-Token"),
):
    # Si existe token configurado en env, validar webhook secreto.
    expected_secret = (settings.telegram_webhook_secret or "").strip()
    if expected_secret and x_telegram_bot_api_secret_token != expected_secret:
        raise HTTPException(status_code=401, detail="Webhook token invalido")

    message = update.get("message") or update.get("edited_message") or {}
    chat = message.get("chat") or {}
    chat_id = chat.get("id")
    text = (message.get("text") or "").strip()

    if not chat_id or not text:
        return {"ok": True, "ignored": True}

    lowered = text.lower()

    # Responder con chat_id a comandos específicos o a cualquier mensaje,
    # ya que el único propósito de este bot es ayudar a obtener el Chat ID.
    is_command = (
        lowered.startswith("/chatid")
        or lowered.startswith("/id")
        or lowered.startswith("/start")
        or lowered.startswith("/help")
    )
    # Responde siempre: comando o mensaje libre
    await telegram_service.send_text_message(
        str(chat_id),
        (
            "📌 *Tu Chat ID de Telegram es:*\n\n"
            f"`{chat_id}`\n\n"
            "Cópialo y pégalo en el campo *Chat ID* del formulario de compra.\n\n"
            "_Este dato es necesario para que el sistema pueda enviarte notificaciones._"
        ),
    )

    return {"ok": True, "replied": True, "chat_id": str(chat_id)}


@router.get("/my-intent", response_model=PaymentStatusResponse)
def get_my_payment_intent(request: Request, db: Session = Depends(get_db)):
    _expire_old_pending(db)

    token = request.cookies.get(PAYMENT_COOKIE)
    if not token:
        return PaymentStatusResponse(has_intent=False)

    # Sincroniza correos antes de resolver estado para reflejar pagos recientes.
    _sync_recent_spin_emails(db)

    intent = db.query(PaymentIntent).filter(PaymentIntent.payment_token == token).first()
    if not intent:
        return PaymentStatusResponse(has_intent=False)

    transfer_account_number = (settings.transfer_account_number or "POR_DEFINIR").strip()
    transfer_bank_name = (settings.transfer_bank_name or "").strip() or None
    transfer_account_holder = (settings.transfer_account_holder or "").strip() or None
    transfer_concept = _build_transfer_concept(intent.payment_token)

    return PaymentStatusResponse(
        has_intent=True,
        status=intent.status,
        plan_code=intent.plan_code,
        plan_label=intent.plan_label,
        exact_amount=float(intent.exact_amount),
        transfer_account_number=transfer_account_number,
        transfer_bank_name=transfer_bank_name,
        transfer_account_holder=transfer_account_holder,
        transfer_concept=transfer_concept,
        expires_at=intent.expires_at,
        paid_at=intent.paid_at,
    )


@router.post("/webhook/spin-oxxo")
def spin_oxxo_webhook(payload: SpinWebhookPayload, db: Session = Depends(get_db)):
    import asyncio
    return asyncio.run(_process_payment_notification(payload.sender_email, payload.email_html, db))


@router.post("/poll-spin-emails")
def poll_spin_emails(
    db: Session = Depends(get_db),
    x_poller_token: str = Header(default="", alias="X-Poller-Token"),
):
    if not settings.spin_mail_poller_token:
        raise HTTPException(status_code=503, detail="SPIN_MAIL_POLLER_TOKEN no configurado")
    if x_poller_token != settings.spin_mail_poller_token:
        raise HTTPException(status_code=401, detail="Token de polling invalido")

    if not settings.spin_mail_imap_host or not settings.spin_mail_username or not settings.spin_mail_password:
        raise HTTPException(status_code=503, detail="Credenciales IMAP no configuradas en env")

    processed = 0
    matched = 0
    failures = []

    mail = None
    try:
        mail = imaplib.IMAP4_SSL(settings.spin_mail_imap_host, settings.spin_mail_imap_port)
        mail.login(settings.spin_mail_username, settings.spin_mail_password)
        mail.select(settings.spin_mail_folder or "INBOX")

        status, search_data = mail.search(None, 'UNSEEN')
        if status != "OK":
            raise HTTPException(status_code=500, detail="No se pudo consultar correos no leídos")

        message_ids = search_data[0].split() if search_data and search_data[0] else []
        if not message_ids:
            # Fallback: revisar correos recientes por si el proveedor los marca como leídos automáticamente.
            status_all, search_all = mail.search(None, 'ALL')
            if status_all == "OK" and search_all and search_all[0]:
                message_ids = search_all[0].split()[-30:]

        for message_id in message_ids[-20:]:
            processed += 1
            fetch_status, msg_data = mail.fetch(message_id, '(RFC822)')
            if fetch_status != "OK" or not msg_data or not msg_data[0]:
                failures.append(f"No se pudo leer correo ID {message_id.decode(errors='ignore')}")
                continue

            raw_email = msg_data[0][1]
            sender, _subject, body = _extract_email_html_and_text(raw_email)

            normalized_sender = _normalize_sender_email(sender)
            if normalized_sender != SPIN_TRUSTED_SENDER:
                continue

            try:
                import asyncio
                asyncio.run(_process_payment_notification(normalized_sender, body or "", db))
                matched += 1
            except HTTPException as exc:
                if exc.status_code == 404:
                    continue
                failures.append(f"Correo ID {message_id.decode(errors='ignore')}: {exc.detail}")

    finally:
        if mail is not None:
            try:
                mail.logout()
            except Exception:
                pass

    return {
        "ok": True,
        "processed": processed,
        "matched": matched,
        "failures": failures,
    }


@router.get("/referral-stats", response_model=ReferralStatsResponse)
def referral_stats(current_user: Main = Depends(get_current_user), db: Session = Depends(get_db)):
    now = _utcnow()
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

    paid_rows = db.query(PaymentIntent).filter(
        PaymentIntent.referral_user_id == current_user.id,
        PaymentIntent.status.in_(["paid", "consumed"]),
    ).all()

    pending_count = db.query(PaymentIntent).filter(
        PaymentIntent.referral_user_id == current_user.id,
        PaymentIntent.status == "pending",
    ).count()

    total_earned = round(sum(float(r.referral_commission_amount or 0.0) for r in paid_rows), 2)
    earned_today = round(sum(
        float(r.referral_commission_amount or 0.0)
        for r in paid_rows
        if _to_utc_if_needed(r.paid_at) and _to_utc_if_needed(r.paid_at) >= today_start
    ), 2)
    total_paid = round(sum(
        float(r.referral_commission_amount or 0.0)
        for r in paid_rows
        if getattr(r, "referral_commission_paid", False)
    ), 2)

    return ReferralStatsResponse(
        referral_code=str(current_user.tlg_id) if current_user.tlg_id else None,
        total_referidos_pagados=len(paid_rows),
        total_ganado=total_earned,
        total_ganado_hoy=earned_today,
        total_pagado=total_paid,
        pagos_pendientes=pending_count,
    )


@router.post("/process-pending-payments")
def process_pending_payments(
    x_process_token: str = Header(default="", alias="X-Process-Token"),
    db: Session = Depends(get_db),
):
    """Procesa manualmente correos de SPIN y valida pagos pendientes"""
    if not settings.spin_mail_poller_token:
        raise HTTPException(status_code=503, detail="SPIN_MAIL_POLLER_TOKEN no configurado")
    if x_process_token != settings.spin_mail_poller_token:
        raise HTTPException(status_code=401, detail="Token de procesamiento inválido")

    if not settings.spin_mail_imap_host or not settings.spin_mail_username or not settings.spin_mail_password:
        raise HTTPException(status_code=503, detail="Credenciales IMAP no configuradas")

    try:
        mail = imaplib.IMAP4_SSL(settings.spin_mail_imap_host, settings.spin_mail_imap_port)
        mail.login(settings.spin_mail_username, settings.spin_mail_password)
        
        status, mailbox_data = mail.select(settings.spin_mail_folder)
        if status != "OK":
            raise HTTPException(status_code=503, detail="No se pudo acceder al buzón IMAP")
        
        # Buscar correos de SPIN
        status, email_ids = mail.search(None, "FROM", SPIN_TRUSTED_SENDER)
        if status != "OK" or not email_ids[0]:
            mail.close()
            mail.logout()
            return {"ok": True, "processed": 0, "message": "No hay correos de SPIN"}
        
        email_list = email_ids[0].split()
        processed = 0
        
        # Procesar últimos 10 correos
        for email_id in email_list[-10:]:
            try:
                status, msg_data = mail.fetch(email_id, "(RFC822)")
                if status != "OK":
                    continue
                
                msg = message_from_bytes(msg_data[0][1])
                sender = (msg.get("from", "") or "").strip().lower()
                
                # Normalizar sender
                angle_match = re.search(r"<([^>]+)>", sender)
                if angle_match:
                    sender = angle_match.group(1).strip().lower()
                
                if sender != SPIN_TRUSTED_SENDER:
                    continue
                
                # Extraer HTML
                html_body = None
                for part in msg.walk():
                    if part.get_content_type() == "text/html":
                        payload = part.get_payload(decode=True)
                        if payload:
                            charset = part.get_content_charset() or "utf-8"
                            html_body = payload.decode(charset, errors="ignore")
                            break
                
                if not html_body:
                    continue
                
                # Extraer monto
                amount_match = re.search(
                    r"Recibiste\s*\$\s*([0-9]+(?:[\.,][0-9]{1,2})?)",
                    html_body,
                    flags=re.IGNORECASE
                )
                if not amount_match:
                    continue
                
                amount = float(amount_match.group(1).replace(",", "."))
                
                # Buscar PaymentIntent pendiente
                intent = db.query(PaymentIntent).filter(
                    PaymentIntent.status == "pending",
                    PaymentIntent.exact_amount == amount,
                ).order_by(PaymentIntent.created_at.asc()).first()
                
                if intent:
                    intent.status = "paid"
                    intent.paid_at = _utcnow()
                    intent.referral_commission_amount = (
                        round(float(intent.base_amount) * 0.20, 2) 
                        if intent.referral_user_id else 0.0
                    )
                    db.commit()
                    processed += 1
            
            except Exception:
                pass
        
        mail.close()
        mail.logout()
        
        return {
            "ok": True,
            "processed": processed,
            "message": f"Se procesaron {processed} pago(s) de SPIN"
        }
    
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"Error al procesar: {str(e)}")
