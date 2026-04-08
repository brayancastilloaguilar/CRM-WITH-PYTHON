#!/usr/bin/env python3
"""
Script para procesar manualmente correos de SPIN y validar pagos
Leer correos IMAP y marcar paymentintents como pagados
"""

import os
import imaplib
import re
import sys
from email import message_from_bytes
from datetime import datetime
from dotenv import load_dotenv
from sqlalchemy.orm import Session
from backend.core.database import SessionLocal
from backend.models import PaymentIntent

load_dotenv()

# Configuración IMAP
IMAP_HOST = os.getenv("SPIN_MAIL_IMAP_HOST")
IMAP_PORT = int(os.getenv("SPIN_MAIL_IMAP_PORT", 993))
IMAP_USERNAME = os.getenv("SPIN_MAIL_USERNAME")
IMAP_PASSWORD = os.getenv("SPIN_MAIL_PASSWORD")
IMAP_FOLDER = os.getenv("SPIN_MAIL_FOLDER", "INBOX")
SPIN_TRUSTED_SENDER = "noreply@spinbyoxxo.com.mx"

def extract_amount_from_email(email_html: str):
    """Extrae el monto del correo de SPIN"""
    # Buscar patrón: "Recibiste $ 99.85"
    amount_match = re.search(
        r"Recibiste\s*\$\s*([0-9]+(?:[\.,][0-9]{1,2})?)",
        email_html,
        flags=re.IGNORECASE
    )
    return float(amount_match.group(1).replace(',', '.')) if amount_match else None

def normalize_sender(sender_value: str) -> str:
    """Normaliza formato del remitente"""
    raw = (sender_value or "").strip().lower()
    if not raw:
        return ""
    angle_match = re.search(r"<([^>]+)>", raw)
    if angle_match:
        return angle_match.group(1).strip().lower()
    return raw

def process_payment_emails():
    """Busca correos de SPIN y procesa pagos"""
    print("📧 Conectando a IMAP...")
    
    if not all([IMAP_HOST, IMAP_USERNAME, IMAP_PASSWORD]):
        print("❌ Credenciales IMAP no configuradas en .env")
        print("   Configura: SPIN_MAIL_IMAP_HOST, SPIN_MAIL_USERNAME, SPIN_MAIL_PASSWORD")
        return False
    
    try:
        # Conectar
        mail = imaplib.IMAP4_SSL(IMAP_HOST, IMAP_PORT)
        mail.login(IMAP_USERNAME, IMAP_PASSWORD)
        print(f"✅ Conectado a {IMAP_HOST}")
        
        # Seleccionar carpeta
        status, mailbox_data = mail.select(IMAP_FOLDER)
        if status != "OK":
            print(f"❌ No se pudo acceder a carpeta {IMAP_FOLDER}")
            return False
        
        # Buscar correos de SPIN recientes (últimas 24 horas)
        status, email_ids = mail.search(None, 'FROM', SPIN_TRUSTED_SENDER)
        if status != "OK":
            print("⚠️  No hay correos de SPIN encontrados")
            mail.close()
            mail.logout()
            return True
        
        email_list = email_ids[0].split()
        print(f"📨 {len(email_list)} correo(s) de SPIN encontrado(s)")
        
        if not email_list:
            print("✅ No hay correos nuevos de SPIN")
            mail.close()
            mail.logout()
            return True
        
        db: Session = SessionLocal()
        processed = 0
        
        # Procesar cada correo
        for email_id in email_list[-5:]:  # Últimos 5 correos
            status, msg_data = mail.fetch(email_id, "(RFC822)")
            if status != "OK":
                continue
            
            msg = message_from_bytes(msg_data[0][1])
            sender = normalize_sender(msg.get("from", ""))
            subject = msg.get("subject", "")
            
            # Validar remitente
            if sender != SPIN_TRUSTED_SENDER:
                print(f"⚠️  Correo de remitente sospechoso: {sender}")
                continue
            
            # Extraer HTML del correo
            html_body = None
            for part in msg.walk():
                if part.get_content_type() == "text/html":
                    payload = part.get_payload(decode=True)
                    if payload:
                        charset = part.get_content_charset() or "utf-8"
                        html_body = payload.decode(charset, errors="ignore")
                        break
            
            if not html_body:
                print(f"⚠️  No se encontró HTML en correo: {subject}")
                continue
            
            # Extraer monto
            amount = extract_amount_from_email(html_body)
            if not amount:
                print(f"⚠️  No se encontró monto en correo: {subject}")
                continue
            
            print(f"\n💵 Monto extraído: ${amount:.2f}")
            
            # Buscar PaymentIntent pendiente
            intent = db.query(PaymentIntent).filter(
                PaymentIntent.status == "pending",
                PaymentIntent.exact_amount == amount,
            ).order_by(PaymentIntent.created_at.asc()).first()
            
            if intent:
                print(f"✅ ¡PaymentIntent coincide!")
                print(f"   • ID Intención: {intent.id}")
                print(f"   • Plan: {intent.plan_label}")
                print(f"   • Monto: ${intent.exact_amount:.2f}")
                
                intent.status = "paid"
                intent.paid_at = datetime.utcnow()
                db.commit()
                processed += 1
                print(f"✅ PaymentIntent #{intent.id} marcado como PAGADO")
                
            else:
                print(f"❌ No hay PaymentIntent pendiente que coincida con ${amount:.2f}")
                # Listar intenciones pendientes para debug
                pending = db.query(PaymentIntent).filter(
                    PaymentIntent.status == "pending"
                ).order_by(PaymentIntent.created_at.desc()).limit(3).all()
                if pending:
                    print(f"   📋 PaymentIntents pendientes más recientes:")
                    for p in pending:
                        print(f"      • ID {p.id}: ${p.exact_amount:.2f} ({p.plan_label})")
        
        db.close()
        mail.close()
        mail.logout()
        
        print(f"\n{'='*50}")
        print(f"✅ Procesados {processed} pagos")
        print(f"{'='*50}")
        
        return True
        
    except imaplib.IMAP4.error as e:
        print(f"❌ Error IMAP: {e}")
        return False
    except Exception as e:
        print(f"❌ Error: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    success = process_payment_emails()
    sys.exit(0 if success else 1)
