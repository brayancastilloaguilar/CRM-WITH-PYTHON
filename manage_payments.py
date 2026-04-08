#!/usr/bin/env python3
"""
Herramienta interactiva para administrar pagos
Ejecutar desde la linea de comandos para procesar/ver pagos
"""

import os
import sys
import requests
from dotenv import load_dotenv
from sqlalchemy.orm import Session
from backend.core.database import SessionLocal
from backend.models import PaymentIntent

load_dotenv()

BASE_URL = "http://localhost:8000"
POLLER_TOKEN = os.getenv("SPIN_MAIL_POLLER_TOKEN", "ca06bra1Goku+&")

def print_menu():
    print("\n" + "="*60)
    print("💳 HERRAMIENTA DE PROCESAMIENTO DE PAGOS")
    print("="*60)
    print("1. ⚡ Procesar correos SPIN (Validar pagos nuevos)")
    print("2. 📋 Ver pagos pendientes")
    print("3. ✅ Ver pagos pagados")
    print("4. 🔍 Ver detalles de un pago")
    print("5. 🚀 Procesar vía API")
    print("0. ❌ Salir")
    print("="*60)

def process_via_script():
    """Procesa pagos usando el script Python"""
    print("\n⏳ Procesando correos SPIN localmente...")
    os.system(f"{sys.executable} process_payments.py")

def process_via_api():
    """Procesa pagos usando la API"""
    print("\n⏳ Enviando solicitud a API...")
    try:
        response = requests.post(
            f"{BASE_URL}/api/v1/payments/process-pending-payments",
            headers={"X-Process-Token": POLLER_TOKEN},
            timeout=30
        )
        result = response.json()
        print(f"\n✅ Respuesta API:")
        print(f"   • Pagos procesados: {result.get('processed', 0)}")
        print(f"   • Mensaje: {result.get('message', 'N/A')}")
    except Exception as e:
        print(f"❌ Error: {e}")

def list_pending_payments():
    """Lista pagos pendientes"""
    db: Session = SessionLocal()
    payments = db.query(PaymentIntent).filter(
        PaymentIntent.status == "pending"
    ).order_by(PaymentIntent.created_at.desc()).all()
    
    if not payments:
        print("\n✅ No hay pagos pendientes")
        db.close()
        return
    
    print(f"\n📋 PAGOS PENDIENTES ({len(payments)}):")
    print("-" * 60)
    for payment in payments[:10]:  # Mostrar últimos 10
        print(f"ID {payment.id}:")
        print(f"  • Plan: {payment.plan_label}")
        print(f"  • Monto: ${payment.exact_amount:.2f}")
        print(f"  • Creado: {payment.created_at}")
        print(f"  • Vence: {payment.expires_at}")
        print()
    db.close()

def list_paid_payments():
    """Lista pagos ya procesados"""
    db: Session = SessionLocal()
    payments = db.query(PaymentIntent).filter(
        PaymentIntent.status.in_(["paid", "consumed"])
    ).order_by(PaymentIntent.paid_at.desc()).all()
    
    if not payments:
        print("\n ℹ️  No hay pagos procesados")
        db.close()
        return
    
    print(f"\n✅ PAGOS PROCESADOS ({len(payments)}):")
    print("-" * 60)
    for payment in payments[:10]:  # Mostrar últimos 10
        print(f"ID {payment.id}:")
        print(f"  • Plan: {payment.plan_label}")
        print(f"  • Monto: ${payment.exact_amount:.2f}")
        print(f"  • Status: {payment.status}")
        print(f"  • Procesado: {payment.paid_at}")
        print()
    db.close()

def get_payment_details():
    """Ver detalles de un pago específico"""
    db: Session = SessionLocal()
    try:
        payment_id = int(input("Ingresa ID del pago: "))
        payment = db.query(PaymentIntent).filter(PaymentIntent.id == payment_id).first()
        
        if not payment:
            print(f"❌ No encontrado pago con ID {payment_id}")
            db.close()
            return
        
        print(f"\n📌 DETALLES DEL PAGO #{payment.id}:")
        print("-" * 60)
        print(f"Plan: {payment.plan_label}")
        print(f"Monto: ${payment.exact_amount:.2f}")
        print(f"Status: {payment.status}")
        print(f"Creado: {payment.created_at}")
        print(f"Vence: {payment.expires_at}")
        if payment.paid_at:
            print(f"Pagado: {payment.paid_at}")
        if payment.ally_id:
            print(f"Alianza: {payment.ally_id}")
        print()
    except ValueError:
        print("❌ ID inválido")
    finally:
        db.close()

def main():
    if len(sys.argv) > 1:
        command = sys.argv[1].lower()
        if command == "process":
            process_via_script()
        elif command == "pending":
            list_pending_payments()
        elif command == "paid":
            list_paid_payments()
        else:
            print("Comando desconocido")
        return
    
    while True:
        print_menu()
        choice = input("\nSelecciona opción: ").strip()
        
        if choice == "1":
            process_via_script()
        elif choice == "2":
            list_pending_payments()
        elif choice == "3":
            list_paid_payments()
        elif choice == "4":
            get_payment_details()
        elif choice == "5":
            process_via_api()
        elif choice == "0":
            print("\n👋 Saliendo...")
            break
        else:
            print("❌ Opción inválida")

if __name__ == "__main__":
    main()
