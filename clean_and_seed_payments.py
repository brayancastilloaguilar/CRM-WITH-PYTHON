#!/usr/bin/env python
"""
Limpia datos de prueba incorrectos y siembra pagos con los precios correctos de planes
"""
import os
import sys
from datetime import datetime, timezone, timedelta

# Agregar backend a sys.path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from backend.core.database import SessionLocal, engine
from backend.models import PaymentIntent, Main

# Precios correctos según configuración de planes
PLAN_PRICES = {
    "semanal": 35.0,
    "quincenal": 60.0,
    "mensual": 99.0,
}

def main():
    db = SessionLocal()
    
    try:
        # 1. Eliminar pagos anteriores (limpiar datos de prueba)
        print("🗑️  Eliminando pagos de prueba incorrectos...")
        deleted = db.query(PaymentIntent).delete()
        db.commit()
        print(f"   ✓ Eliminados {deleted} pagos\n")
        
        # 2. Crear pagos de prueba con precios correctos
        print("📝 Creando pagos de prueba con precios correctos...")
        
        now = datetime.now(timezone.utc)
        payments = []
        
        # Pago: Semanal ($35) - consumed/paid
        payment1 = PaymentIntent(
            plan_code="semanal",
            plan_label="Semanal",
            base_amount=35.0,
            exact_amount=35.25,  # + centavos aleatorios
            full_name="Admin Test User",
            contact="-123456789",
            business_note="Test payment for weekly plan - chat_id:-123456789",
            ally_id=None,
            referral_user_id=None,
            referral_commission_amount=0.0,
            payment_token="test_token_semanal_001",
            status="consumed",
            paid_at=now - timedelta(days=1),
            created_at=now - timedelta(days=1),
            expires_at=now + timedelta(hours=1),
            consumed_at=now,
        )
        payments.append(payment1)
        print(f"   ✓ Pago Semanal: $35.0 (consumed)")
        
        # Pago: Quincenal ($60) - paid
        payment2 = PaymentIntent(
            plan_code="quincenal",
            plan_label="Quincenal",
            base_amount=60.0,
            exact_amount=60.45,  # + centavos aleatorios
            full_name="Test Super Admin",
            contact="-987654321",
            business_note="Test payment for biweekly plan - chat_id:-987654321",
            ally_id=None,
            referral_user_id=None,
            referral_commission_amount=0.0,
            payment_token="test_token_quincenal_001",
            status="paid",
            paid_at=now - timedelta(hours=2),
            created_at=now - timedelta(hours=3),
            expires_at=now + timedelta(hours=1),
        )
        payments.append(payment2)
        print(f"   ✓ Pago Quincenal: $60.0 (paid)")
        
        # Pago: Mensual ($99) - consumed
        payment3 = PaymentIntent(
            plan_code="mensual",
            plan_label="Mensual",
            base_amount=99.0,
            exact_amount=99.87,  # + centavos aleatorios
            full_name="Monthly Plan User",
            contact="-111111111",
            business_note="Test payment for monthly plan - chat_id:-111111111",
            ally_id=None,
            referral_user_id=None,
            referral_commission_amount=0.0,
            payment_token="test_token_mensual_001",
            status="consumed",
            paid_at=now - timedelta(days=5),
            created_at=now - timedelta(days=5),
            expires_at=now + timedelta(hours=1),
            consumed_at=now - timedelta(days=4),
        )
        payments.append(payment3)
        print(f"   ✓ Pago Mensual: $99.0 (consumed)")
        
        # Agregar todos los pagos
        db.add_all(payments)
        db.commit()
        
        print(f"\n✅ Se agregaron {len(payments)} pagos de prueba correctamente\n")
        
        # 3. Verificar el total de ingresos esperado
        print("📊 Resumen de pagos:")
        total_base = db.query(PaymentIntent).all()
        consumed_paid = [p for p in total_base if p.status in ["paid", "consumed"]]
        sum_base = sum(p.base_amount for p in consumed_paid)
        sum_exact = sum(p.exact_amount for p in consumed_paid)
        
        print(f"   Total pagos: {len(total_base)}")
        print(f"   Pagos paid/consumed: {len(consumed_paid)}")
        print(f"   Suma base_amount (ingresos plan): ${sum_base:.2f}")
        print(f"   Suma exact_amount (con centavos): ${sum_exact:.2f}")
        print(f"\n✓ Ingresos esperados en dashboard: $194.00 (35 + 60 + 99)")
        
    except Exception as e:
        print(f"❌ Error: {e}")
        db.rollback()
        sys.exit(1)
    finally:
        db.close()

if __name__ == "__main__":
    main()
